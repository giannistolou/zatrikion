"""Two players on one computer, and a clock for a game on a real board."""

import chess
import chess.pgn
from gi.repository import Adw, Gdk, GLib, Gtk

from ..core import variants
from ..core.clock import Clock
from ..i18n import _
from . import ds, sounds
from .game import STATUS, GameView, format_clock
from .pgnopen import save_pgn
from .widgets import button, label, page

CLOCKS = ((3, 0), (3, 2), (5, 0), (5, 3), (10, 0), (10, 5), (15, 10), (30, 0), (60, 30))


def _names():
    return [f"{m}+{i}" for m, i in CLOCKS]


def ask_two_players(window):
    """Choose variant and clock, then start."""
    settings = window.settings
    rows = Gtk.ListBox(css_classes=["boxed-list"], selection_mode=Gtk.SelectionMode.NONE)
    keys = list(variants.NAMES)
    variant = Adw.ComboRow(title=_("Variant"),
                           model=Gtk.StringList.new(list(variants.NAMES.values())),
                           selected=keys.index(settings["variant"]))
    clock = Adw.ComboRow(title=_("Clock"),
                         model=Gtk.StringList.new([_("No clock")] + _names()),
                         selected=settings["two_clock"])
    flip = Adw.SwitchRow(title=_("Turn the board after each move"),
                         active=settings["two_flip"])
    for row in (variant, clock, flip):
        rows.append(row)
    dialog = Adw.AlertDialog(heading=_("Two players"), extra_child=rows)
    dialog.add_response("cancel", _("Cancel"))
    dialog.add_response("start", _("Start"))
    dialog.set_response_appearance("start", Adw.ResponseAppearance.SUGGESTED)
    dialog.set_default_response("start")

    def answered(_dialog, response):
        if response != "start":
            return
        settings["variant"] = keys[variant.get_selected()]
        settings["two_clock"] = clock.get_selected()
        settings["two_flip"] = flip.get_active()
        control = CLOCKS[clock.get_selected() - 1] if clock.get_selected() else None
        window.open_two_players(keys[variant.get_selected()], control, flip.get_active())

    dialog.connect("response", answered)
    dialog.present(window)


class TwoPlayerGame(GameView):
    def __init__(self, window, variant, control, flip):
        title = _("Two players")
        if variant != "standard":
            title += " · " + variants.NAMES[variant]
        super().__init__(window, title)
        self.flip = flip
        self._position = variants.start_board(variant)
        self._clock = Clock(*control) if control else None
        self._ended = None  # (winner or None, reason)
        self._undo = button(_("Take Back"), self._take_back, "pill")
        again = button(_("New Game"), lambda: ask_two_players(window), "pill")
        export = button(_("Export PGN"), self._export, "pill")
        self.set_actions(self._undo, again, export)
        self._timer = GLib.timeout_add(100, self._tick) if self._clock else None
        self._after_move()

    def close(self):
        if self._timer:
            GLib.source_remove(self._timer)
            self._timer = None

    def orientation(self):
        return self._position.turn if self.flip else chess.WHITE

    def movable(self):
        return self._position.turn

    def draw(self):
        bottom = self.orientation()
        for card, color in zip(self.cards, (not bottom, bottom)):
            card.set_player(_("White") if color else _("Black"), None, color)
        super().draw()
        self._tick()

    def _move(self, move):
        if self.over:
            return
        self._position.push(move)
        self._viewing = None
        if self._clock:
            if self._clock.running is None:
                self._clock.start(self._position.turn)  # starts after the first move
            else:
                self._clock.press()
        self._after_move()

    def _after_move(self):
        outcome = self._position.outcome(claim_draw=True)
        if outcome:
            if outcome.termination == chess.Termination.CHECKMATE:
                reason = STATUS["mate"]
            elif outcome.termination == chess.Termination.STALEMATE:
                reason = STATUS["stalemate"]
            elif outcome.winner is None:
                reason = _("Drawn position")
            else:
                reason = STATUS["variantEnd"]
            self._finish(outcome.winner, reason)
            return
        self.draw()
        self.status.set_label(_("White to move.") if self._position.turn
                              else _("Black to move."))
        self._undo.set_sensitive(bool(self._position.move_stack))

    def _take_back(self):
        if not self._position.move_stack:
            return
        self._position.pop()
        self._viewing = None
        self.over, self._ended = False, None
        self.overlay.hide_card()
        if self._clock:
            self._clock.stop()
            if self._position.move_stack:
                self._clock.start(self._position.turn)
        self._after_move()

    def _tick(self):
        if not self._clock:
            for card in self.cards:
                card.clock.set_visible(False)
            return True
        flagged = self._clock.flagged()
        if flagged is not None and not self.over:
            winner = not flagged
            if self._position.has_insufficient_material(winner):
                winner = None
            self._finish(winner, STATUS["outoftime"])
        for card in self.cards:
            card.clock.set_visible(True)
            card.clock.set_label(format_clock(self._clock.remaining(card.colour)))
            if self._clock.running == card.colour:
                card.clock.add_css_class("running")
            else:
                card.clock.remove_css_class("running")
        return True

    def _finish(self, winner, reason):
        self.over, self._ended = True, (winner, reason)
        sounds.play("end")
        self._viewing = None
        if self._clock:
            self._clock.stop()
        self.draw()
        title = (_("Draw") if winner is None else _("White wins")
                 if winner else _("Black wins"))
        close = button(_("Look at the Board"), self.overlay.hide_card, "pill", "flat")
        self.overlay.show(title, reason, [close], winner is not None)
        self.status.set_label(f"{title}. {reason}")

    def _export(self):
        game = chess.pgn.Game.from_board(self._position)
        game.headers.update(White=_("White"), Black=_("Black"))
        if self._ended:
            winner = self._ended[0]
            game.headers["Result"] = ("1/2-1/2" if winner is None
                                      else "1-0" if winner else "0-1")
        save_pgn(self.window, str(game))


class ClockPage:
    """Press your side, or Space, when you have moved."""

    def __init__(self, window):
        self.window = window
        self._space_down = False
        self._control = Gtk.DropDown(model=Gtk.StringList.new(_names()),
                                     selected=window.settings["clock_control"],
                                     tooltip_text=_("Clock"))
        self._control.connect("notify::selected", self._picked)

        faces = ds.box(horizontal=True, gap=ds.S4, homogeneous=True, vexpand=True)
        self._faces = {}
        for color in (chess.WHITE, chess.BLACK):
            who, time = label("", xalign=0.5), label("", "face-time", xalign=0.5)
            face = Gtk.Button(css_classes=["card", "clockface"], child=ds.box(
                who, time, gap=ds.S2, valign=Gtk.Align.CENTER))
            face.connect("clicked", lambda _b, c=color: self._clicked(c))
            faces.append(face)
            self._faces[color] = (face, who, time)

        self._pause_button = button(_("Pause"), self._toggle_pause, "pill")
        buttons = ds.box(self._pause_button, button(_("Reset"), self._reset, "pill"),
                         horizontal=True, gap=ds.S3, halign=Gtk.Align.CENTER)
        hint = label(_("Press Space or your side when you have moved."), "dimmed",
                     xalign=0.5)
        content = ds.pad(ds.box(faces, hint, buttons, gap=ds.S4, focusable=True), ds.S5)
        keys = Gtk.EventControllerKey(propagation_phase=Gtk.PropagationPhase.CAPTURE)
        keys.connect("key-pressed", self._key)
        keys.connect("key-released", self._released)
        self.page = page(_("Chess clock"), content, (self._control,))
        self.page.add_controller(keys)
        content.connect("map", lambda w: w.grab_focus())
        self._reset()
        self._timer = GLib.timeout_add(100, self._tick)

    def close(self):
        if self._timer:
            GLib.source_remove(self._timer)
            self._timer = None

    def _picked(self, dropdown, _param):
        self.window.settings["clock_control"] = dropdown.get_selected()
        self._reset()

    def _reset(self):
        self._clock = Clock(*CLOCKS[self._control.get_selected()])
        self._moves = 0
        self._tick()

    def _press(self):
        if self._clock.flagged() is not None or self._clock.paused:
            return
        if self._clock.running is None:
            self._clock.start(chess.WHITE)
        else:
            self._moves += 1
            self._clock.press()
        self._tick()

    def _clicked(self, color):
        if self._clock.running in (None, color):
            self._press()

    def _toggle_pause(self):
        if self._clock.paused:
            self._clock.resume()
        else:
            self._clock.pause()
        self._tick()

    def _key(self, _controller, key, _code, _state):
        if key == Gdk.KEY_space:
            if not self._space_down:  # a held key counts once
                self._space_down = True
                self._press()
            return True
        if key == Gdk.KEY_Escape and self._clock.running is not None:
            if not self._clock.paused:
                self._clock.pause()
                self._tick()
                return True
        return False

    def _released(self, _controller, key, _code, _state):
        if key == Gdk.KEY_space:
            self._space_down = False

    def _tick(self):
        flagged = self._clock.flagged()
        for color, (face, who, time) in self._faces.items():
            name = _("White") if color else _("Black")
            if flagged == color:
                name += " · " + STATUS["outoftime"]
            elif self._clock.running == color:
                name += " · " + (_("Paused") if self._clock.paused else _("to move"))
            who.set_label(name)
            time.set_label(format_clock(self._clock.remaining(color)))
            if self._clock.running == color:
                face.add_css_class("running")
            else:
                face.remove_css_class("running")
        self._pause_button.set_label(_("Resume") if self._clock.paused else _("Pause"))
        self._pause_button.set_sensitive(self._clock.running is not None
                                         and flagged is None)
        return True
