"""The Mistakes tab: patterns across games, and the positions to practise."""

import datetime

import chess
from gi.repository import Adw, GLib, Gtk

from ..core import coach
from ..i18n import _, ngettext
from . import ds
from .board import Board
from .coach import CoachBox
from .widgets import BoardColumn, Split, button, label, page

KIND_TITLES = {
    "hung_piece": (_("Left a piece to be taken"),
                   _("Before you move, look at every piece your opponent can capture.")),
    "missed_material": (_("Missed winning a piece"),
                        _("Check every capture, even the ones that look odd.")),
    "allowed_mate": (_("Allowed checkmate"),
                     _("Look at every check your opponent has after your move.")),
    "missed_mate": (_("Missed checkmate"), _("Look at your own checks first.")),
    "other": (_("Other errors"), _("Compare two or three moves before choosing one.")),
}
PHASE_TITLES = {"opening": _("Opening"), "middlegame": _("Middlegame"),
                "endgame": _("Endgame")}
LIMIT = 40


def _clear(box):
    while child := box.get_first_child():
        box.remove(child)


class MistakesView(Gtk.Box):
    def __init__(self, window):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=ds.S6)
        self.window = window
        self.data = None
        self._content = self

    def show_data(self, stats):
        self.data = stats
        _clear(self._content)

        if not stats["games"]:
            self.append(label(_("Analyze some games to see your mistakes."), "dimmed"))
            return

        kinds = Adw.PreferencesGroup(title=_("What goes wrong"))
        for kind, count in sorted(stats["kinds"].items(), key=lambda k: -k[1]):
            if count:
                title, tip = KIND_TITLES[kind]
                row = Adw.ActionRow(title=title, subtitle=tip)
                row.add_suffix(label(str(count), "title-3", wrap=False))
                kinds.add(row)
        self._content.append(kinds)

        phases = Adw.PreferencesGroup(title=_("When it happens"))
        top = max([p["rate"] for p in stats["phases"].values()] + [1])
        for name, data in stats["phases"].items():
            row = Adw.ActionRow(title=PHASE_TITLES[name], subtitle=_(
                "{rate} errors per 100 moves").format(rate=data["rate"]))
            bar = Gtk.ProgressBar(fraction=data["rate"] / top, width_request=160,
                                  valign=Gtk.Align.CENTER)
            row.add_suffix(bar)
            phases.add(row)
        self._content.append(phases)

        if stats["openings"]:
            openings = Adw.PreferencesGroup(title=_("Openings to work on"))
            for opening in stats["openings"]:
                row = Adw.ActionRow(title=opening["name"], use_markup=False,
                                    subtitle=ngettext("{n} game", "{n} games", opening["games"]).format(
                    n=opening["games"]))
                row.add_suffix(label(f"{opening['accuracy']}%", wrap=False))
                openings.add(row)
            self._content.append(openings)

        if self.window.coach_tool():
            advice = Adw.PreferencesGroup(title=_("Coach"))
            advice.add(CoachBox(self.window, _("Get Advice"),
                                lambda: coach.summary_prompt(stats)))
            self.append(advice)

        missed = Adw.PreferencesGroup(
            title=_("Positions to practice"),
            description=_("Your most costly moves. Find the better one."))
        for index, mistake in enumerate(stats["mistakes"][:LIMIT]):
            date = datetime.date.fromtimestamp(mistake["date"] / 1000).strftime("%x")
            row = Adw.ActionRow(
                activatable=True, use_markup=False,
                title=_("{kind}: you played {move}").format(
                    kind=KIND_TITLES[mistake["kind"]][0], move=mistake["played"]),
                subtitle=_("Against {name}, {date}, {phase}").format(
                    name=mistake["opponent"], date=date,
                    phase=PHASE_TITLES[mistake["phase"]].lower()))
            row.add_suffix(Gtk.Image.new_from_icon_name("go-next-symbolic"))
            row.connect("activated",
                        lambda _row, i=index: self.window.open_practice(i))
            missed.add(row)
        self._content.append(missed)


class PracticePage:
    def __init__(self, window, mistakes, index):
        self.window = window
        self.mistakes = mistakes[:LIMIT]
        self.index = index
        self.board = Board(self._move)
        column = BoardColumn(board=self.board)
        panel = ds.box(gap=ds.S3)
        self._heading = label("", "title-2")
        self._info = label("", "dimmed")
        self._feedback = label("", "card", "padded")
        self._coach = CoachBox(window, _("Explain This Mistake"),
                               lambda: coach.mistake_prompt(self.mistake))
        for widget in (self._heading, self._info, self._feedback,
                       button(_("Show Better Move"), self._reveal, "pill"),
                       button(_("Next Position"), self._next, "pill", "suggested-action"),
                       button(_("Open the Game"), self._open, "pill"), self._coach):
            panel.append(widget)
        self._coach.set_visible(bool(window.coach_tool()))
        self.page = page(_("Practice"), Split(column, panel))
        self._load()

    def close(self):
        self._coach.stop()

    @property
    def mistake(self):
        return self.mistakes[self.index]

    def _load(self):
        mistake = self.mistake
        self.position = chess.Board(mistake["fen"])
        self.board.orientation = mistake["color"]
        self._heading.set_label(_("White to play") if mistake["color"]
                                else _("Black to play"))
        self._info.set_label(_("{kind}. In the game you played {move}.").format(
            kind=KIND_TITLES[mistake["kind"]][0], move=mistake["played"]))
        self._say(_("Find a better move."))
        self._coach.reset()
        self.board.show_position(self.position, None, mistake["color"])

    def _say(self, text, tone=None):
        self._feedback.set_label(text)
        self._feedback.set_css_classes(["card", "padded"] + ([tone] if tone else []))

    def _move(self, move):
        after = self.position.copy()
        after.push(move)
        if move.uci() == self.mistake["best"] or after.is_checkmate():
            self.board.show_position(after, move, None)
            self._say("✓ " + _("That is the engine's move."), "good")
            return
        self._say("✗ " + (_("That is what you played in the game.")
                          if move.uci() == self.mistake["uci"]
                          else _("Not the engine's choice. Try again.")), "bad")
        self.board.show_position(after, move, None)
        index = self.index

        def back():
            if index == self.index and self.board.movable is None:
                self.board.show_position(self.position, None, self.mistake["color"])

        GLib.timeout_add(700, lambda: back() and False)

    def _reveal(self):
        if self.mistake["best"]:
            self.board.show_position(self.position, None, self.mistake["color"],
                                     chess.Move.from_uci(self.mistake["best"]))
            self._say(_("Best was {move}.").format(move=self.mistake["best_san"]))

    def _next(self):
        self.index = (self.index + 1) % len(self.mistakes)
        self._load()

    def _open(self):
        mistake = self.mistake
        self.window.open_review(mistake["game_id"], mistake["ply"] + 1)
