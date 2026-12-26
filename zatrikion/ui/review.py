"""Step through a reviewed game, and try your own moves with a live engine."""

import io
import threading

import chess
import chess.pgn
from gi.repository import Adw, Gdk, GLib, Gtk, Pango, PangoCairo

from ..core.analysis import (LABELS, VERSION, LiveEngine, analyse_game, move_accuracy,
                             open_engine, san_line, win_percent)
from ..core.explain import explain
from ..core.insights import PHASES, phase, user_color
from ..i18n import _
from . import style
from . import ds
from .board import Board
from .pgnopen import save_pgn
from .players import BADGES, MARKED, MoveList, PlayerCard, badge
from .util import on_main, run_async
from .widgets import BoardColumn, Split, button, icon_button, label, page

PHASE_NAMES = {"opening": _("Opening"), "middlegame": _("Middlegame"),
               "endgame": _("Endgame")}
KEY = ("brilliant", "great", "mistake", "miss", "blunder")


def format_score(score):
    if "mate" in score:
        if score["mate"] == 0:
            return "1-0" if score["white_wins"] else "0-1"
        return f"#{score['mate']}"
    return f"{score['cp'] / 100:+.1f}"


def standing(score):
    """The score in words."""
    chance = win_percent(score)
    for limit, words in ((85, _("White is winning")), (65, _("White is better")),
                         (35, _("The game is balanced")), (15, _("Black is better"))):
        if chance >= limit:
            return words
    return _("Black is winning")


class EvalBar(Gtk.DrawingArea):
    """White's share from the bottom, with the number on it."""

    def __init__(self):
        super().__init__(width_request=30, vexpand=True)
        self.score, self.flipped = {"cp": 0}, False
        self.set_draw_func(self._draw)

    def show(self, score, flipped):
        self.score, self.flipped = score, flipped
        wide = self.create_pango_layout(format_score(score).lstrip("+")).get_pixel_size()[0]
        self.set_size_request(max(30, wide), -1)
        self.update_property([Gtk.AccessibleProperty.LABEL],
                             [f"{format_score(score)}. {standing(score)}"])
        self.queue_draw()

    def _draw(self, _area, context, width, height):
        share = win_percent(self.score) / 100
        context.set_source_rgb(0.16, 0.11, 0.08)
        context.rectangle(0, 0, width, height)
        context.fill()
        context.set_source_rgb(0.96, 0.91, 0.85)
        context.rectangle(0, 0 if self.flipped else height * (1 - share), width,
                          height * share)
        context.fill()
        text = format_score(self.score).lstrip("+")
        layout = self.create_pango_layout(text)
        attributes = Pango.AttrList()
        attributes.insert(Pango.attr_scale_new(0.75))
        attributes.insert(Pango.attr_weight_new(Pango.Weight.BOLD))
        layout.set_attributes(attributes)
        white_at_bottom = not self.flipped
        leading_white = share >= 0.5
        bottom = leading_white == white_at_bottom
        if leading_white:
            context.set_source_rgb(0.16, 0.11, 0.08)
        else:
            context.set_source_rgb(0.96, 0.91, 0.85)
        wide, high = layout.get_pixel_size()
        context.move_to((width - wide) / 2, height - high - 2 if bottom else 2)
        PangoCairo.show_layout(context, layout)


class EvalGraph(Gtk.DrawingArea):
    """White's chances over the game. Point for details, click to jump."""

    def __init__(self, on_pick, describe):
        super().__init__(height_request=110, hexpand=True, has_tooltip=True)
        self.values, self.marks, self.current = [], {}, 0
        self.set_draw_func(self._draw)
        click = Gtk.GestureClick()
        click.connect("pressed", lambda _g, _n, x, _y: on_pick(self._index(x)))
        self.add_controller(click)

        def tooltip(_widget, x, _y, _keyboard, tip):
            tip.set_text(describe(self._index(x)))
            return True

        self.connect("query-tooltip", tooltip)
        self.update_property([Gtk.AccessibleProperty.LABEL],
                             [_("Winning chances over the game")])

    def _index(self, x):
        last = max(0, len(self.values) - 1)
        return max(0, min(last, round(x / max(1, self.get_width()) * last)))

    def _draw(self, _area, context, width, height):
        ink = self.get_color()
        fg = ink.red, ink.green, ink.blue
        context.set_source_rgba(*fg, 0.06)
        context.rectangle(0, 0, width, height)
        context.fill()
        if len(self.values) < 2:
            return
        step = width / (len(self.values) - 1)
        y_of = lambda value: 5 + (height - 10) * (1 - value / 100)
        context.move_to(0, height)
        for index, value in enumerate(self.values):
            context.line_to(index * step, y_of(value))
        context.line_to(width, height)
        context.close_path()
        context.set_source_rgba(*fg, 0.3)
        context.fill()
        context.set_line_width(1)
        context.set_source_rgba(*fg, 0.5)
        context.move_to(0, height / 2)
        context.line_to(width, height / 2)
        context.stroke()
        context.set_line_width(2)
        context.set_source_rgb(*style.accent())
        context.move_to(self.current * step, 0)
        context.line_to(self.current * step, height)
        context.stroke()
        for index, kind in self.marks.items():
            context.new_path()
            context.arc(index * step, y_of(self.values[index]), 4, 0, 6.2832)
            context.set_source_rgb(*style.rgb(BADGES[kind][1]))
            context.fill()


class ReviewPage:
    def __init__(self, window, game_id):
        self.window = window
        self.game_id = game_id
        self.game = window.store.get(game_id)
        parsed = chess.pgn.read_game(io.StringIO(self.game["pgn"]))
        self._positions = [parsed.board()]
        self._played = list(parsed.mainline_moves())
        self._sans = []
        for move in self._played:
            position = self._positions[-1].copy()
            self._sans.append(position.san(move))
            position.push(move)
            self._positions.append(position)
        self.ply = 0
        self._line = None  # the board while trying own moves
        self._line_score = None
        self._live = None
        self._autoplay = None
        self._stop = threading.Event()
        color = user_color(self.game)
        self._mine = chess.WHITE if color is None else color

        self.board = Board(self._try_move)
        self.board.orientation = self._mine
        self.cards = [PlayerCard(), PlayerCard()]  # top, bottom
        self.eval_bar = EvalBar()
        board_row = ds.box(self.eval_bar, self.board, horizontal=True, gap=ds.S2)

        controls = ds.box(horizontal=True, gap=ds.S2, halign=Gtk.Align.CENTER)
        controls.append(icon_button("go-first-symbolic", _("First move"), lambda: self.go(0)))
        controls.append(icon_button("go-previous-symbolic", _("Previous move"),
                                    lambda: self._step(-1)))
        self._play_button = icon_button("media-playback-start-symbolic", _("Play the game"), self._toggle_play,
                                        "suggested-action")
        controls.append(self._play_button)
        for icon, text, action in (
                ("go-next-symbolic", _("Next move"), lambda: self._step(1)),
                ("go-last-symbolic", _("Last move"), lambda: self.go(len(self._played))),
                ("object-flip-vertical-symbolic", _("Flip board"), self._flip)):
            controls.append(icon_button(icon, text, action))
        column = BoardColumn((self.cards[0],), board_row, (self.cards[1], controls),
                             extra=30 + ds.S2)

        panel = ds.box(gap=ds.S3)
        panel.append(label(self.game["opening"] or _("Game review"), "title-3"))
        self._feedback = ds.box(horizontal=True, css_classes=["card", "padded"])
        self._badge = Adw.Bin(valign=Gtk.Align.START)
        words = ds.box(gap=ds.S1, hexpand=True)
        self._title = label("", "heading")
        self._detail = label("")
        self._best = label("", "dimmed", "caption")
        for widget in (self._title, self._detail, self._best):
            words.append(widget)
        self._feedback.append(self._badge)
        self._feedback.append(words)
        panel.append(self._feedback)

        self._back = button(_("Back to the Game"), self.back_to_game, "pill",
                            "suggested-action", visible=False)
        self._undo = button(_("Undo My Move"), self._undo_line, "pill", visible=False)
        self._show_best = button(_("Show the Best Move"), self._reveal, "pill")
        for widget in (self._back, self._undo, self._show_best):
            panel.append(widget)

        jumps = ds.row(gap=ds.S2)
        self._previous_key = button(_("Previous Key"), lambda: self._jump(-1), "pill")
        self._next_key = button(_("Next Key"), lambda: self._jump(1), "pill")
        jumps.append(self._previous_key)
        jumps.append(self._next_key)
        panel.append(jumps)

        self.graph = EvalGraph(self.go, self._describe)
        self._graph_card = ds.box(self.graph, css_classes=["card", "padded"])
        panel.append(self._graph_card)
        self.moves = MoveList(self.go, 220)
        panel.append(ds.box(self.moves, css_classes=["card", "padded"]))
        self._summary = ds.box()
        panel.append(self._summary)
        self._analyze = button(_("Analyze This Game"), self.analyze, "pill",
                               "suggested-action")
        panel.append(self._analyze)
        panel.append(label(_("Drag a piece to try your own move and see what "
                             "changes."), "dimmed", "caption"))

        split = Split(column, panel)
        keys = Gtk.EventControllerKey(propagation_phase=Gtk.PropagationPhase.CAPTURE)
        keys.connect("key-pressed", self._key)
        split.add_controller(keys)
        header = [button(_("Export PGN"),
                         lambda: save_pgn(window, self.game["pgn"]))]
        if self.game["url"]:
            site = "Lichess" if self.game["source"] == "lichess" else "Chess.com"
            header.append(button(_("Open on {site}").format(site=site), self._open))
        self.page = page(_("Game review"), split, header)
        self._render()

    def refresh(self):
        """The background analysis finished this game: show it."""
        game = self.window.store.get(self.game_id)
        if game["analysis"] != self.game["analysis"] and not self._line:
            self.game = game
            self._render()

    def close(self):
        self._stop.set()
        self._pause()
        if self._live:
            self._live.close()
            self._live = None

    def _open(self):
        Gtk.UriLauncher(uri=self.game["url"]).launch(self.window, None, None)

    # Moving through the game

    def _key(self, _controller, key, _code, _state):
        if self.board.has_focus():
            return False  # the arrows move the board cursor there
        actions = {Gdk.KEY_Left: lambda: self._step(-1),
                   Gdk.KEY_Right: lambda: self._step(1),
                   Gdk.KEY_Home: lambda: self.go(0),
                   Gdk.KEY_End: lambda: self.go(len(self._played)),
                   Gdk.KEY_Escape: self.back_to_game if self._line else None}
        action = actions.get(key)
        if not action:
            return False
        action()
        return True

    def _step(self, delta):
        self._pause()
        if self._line and delta < 0:
            self._undo_line()
        else:
            self.go(self.ply + delta)

    def _toggle_play(self):
        if self._autoplay:
            self._pause()
            return
        if self.ply >= len(self._played):
            self.go(0)

        def tick():
            if self.ply >= len(self._played):
                self._pause()
                return False
            self.go(self.ply + 1)
            return True

        self._autoplay = GLib.timeout_add(1100, tick)
        self._play_button.set_icon_name("media-playback-pause-symbolic")

    def _pause(self):
        if self._autoplay:
            GLib.source_remove(self._autoplay)
            self._autoplay = None
        self._play_button.set_icon_name("media-playback-start-symbolic")

    def _key_plies(self):
        analysis = self.game["analysis"]
        if not analysis:
            return []
        return [i + 1 for i, m in enumerate(analysis["moves"]) if m["label"] in KEY]

    def _jump(self, direction):
        self._pause()
        plies = self._key_plies()
        ahead = [p for p in plies if (p > self.ply if direction > 0 else p < self.ply)]
        if ahead:
            self.go(min(ahead) if direction > 0 else max(ahead))

    def _flip(self):
        self.board.orientation = not self.board.orientation
        self._set_cards()
        self.go(self.ply) if not self._line else self._show_line()

    def _set_cards(self):
        for card, color in zip(self.cards, (not self.board.orientation,
                                            self.board.orientation)):
            side = "white" if color else "black"
            card.set_player(self.game[side], self.game[f"{side}_rating"], color)

    # Trying own moves

    def _engine(self):
        if not self._live:
            path = self.window.engine_path()
            if not path:
                return None
            self._live = LiveEngine(
                path, max(14, self.window.settings["depth"]),
                lambda *result: on_main(self._line_result, *result),
                lambda error: on_main(self.window.toast, error))
        return self._live

    def _try_move(self, move):
        if self.window.live_games or not self._engine():
            self.window.engine_allowed()
            self._show_line() if self._line else self.go(self.ply)
            return
        self._pause()
        if self._line is None:
            self._line = self._positions[self.ply].copy()
        self._line.push(move)
        self._line_score = None
        self._show_line()
        self._engine().request(self._line)

    def _undo_line(self):
        if self._line and len(self._line.move_stack) > self.ply + 1:
            self._line.pop()
            self._line_score = None
            self._show_line()
            self._engine().request(self._line)
        else:
            self.back_to_game()

    def back_to_game(self):
        self.go(self.ply)

    def _show_line(self, arrow=None):
        board = self._line
        self.board.show_position(board, board.peek(), board.turn, arrow)
        for card in self.cards:
            card.set_position(board, True)
        for widget, visible in ((self._back, True), (self._undo, True),
                                (self._show_best, False)):
            widget.set_visible(visible)
        replay = self._positions[self.ply].copy()
        own = []
        for move in board.move_stack[self.ply:]:
            own.append(replay.san(move))
            replay.push(move)
        self._badge.set_child(None)
        self._title.set_label(_("Your line: {moves}").format(moves=" ".join(own)))
        if self._line_score is None:
            self._detail.set_label(_("Stockfish is thinking"))
            self._best.set_label("")

    def _line_result(self, board, score, line):
        if not self._line or board.fen() != self._line.fen():
            return
        self._line_score = score
        self.eval_bar.show(score, not self.board.orientation)
        analysis = self.game["analysis"]
        text = f"{format_score(score)}. {standing(score)}."
        if analysis:
            then = (analysis["moves"][self.ply - 1]["score"] if self.ply
                    else analysis["start"])
            mover = self._positions[self.ply].turn
            change = (1 if mover else -1) * (win_percent(score) - win_percent(then))
            side = _("White") if mover else _("Black")
            verdict = (_("That is better for {side} than the game.") if change > 5 else
                       _("That is worse for {side} than the game.") if change < -5 else
                       _("That is about as good as the game."))
            verdict = verdict.format(side=side)
            text += " " + verdict + " " + _("In the game it was {score}.").format(
                score=format_score(then))
        self._detail.set_label(text)
        replies = san_line(board, line, 5)
        self._best.set_label(_("Best continuation: {line}").format(
            line=" ".join(replies)) if replies else "")
        if line:
            self.board.show_position(board, board.peek(), board.turn, line[0])

    def _reveal(self):
        analysis = self.game["analysis"]
        if not analysis:
            return
        self._pause()
        index = max(0, self.ply - 1)
        info = analysis["moves"][index] if self._played else None
        if info and info["best"]:
            self.board.show_position(self._positions[index], None,
                                     self._positions[index].turn,
                                     chess.Move.from_uci(info["best"]))

    # Showing

    def _describe(self, ply):
        analysis = self.game["analysis"]
        if not analysis or not ply:
            return _("Start position")
        info = analysis["moves"][ply - 1]
        return (f"{(ply + 1) // 2}{'.' if ply % 2 else '...'} {self._sans[ply - 1]}, "
                f"{BADGES[info['label']][2]}, {format_score(info['score'])}")

    def go(self, ply):
        self.ply = max(0, min(ply, len(self._played)))
        self._line = None
        analysis = self.game["analysis"]
        last = self._played[self.ply - 1] if self.ply else None
        position = self._positions[self.ply]
        mark, arrow = None, None
        info = analysis["moves"][self.ply - 1] if analysis and self.ply else None
        if info:
            symbol, colour, name = BADGES[info["label"]]
            mark = (last.to_square, symbol, colour)
            if info["label"] in ("inaccuracy", "mistake", "miss", "blunder") and info["best"]:
                arrow = None  # the button shows it, on the position before
        movable = position.turn if not position.is_game_over() else None
        self.board.show_position(position, last, movable, arrow, mark)
        for card in self.cards:
            card.set_position(position, True)
        self._back.set_visible(False)
        self._undo.set_visible(False)
        self._show_best.set_visible(bool(info and info["best"]
                                         and info["uci"] != info["best"]))
        self._feedback.set_css_classes(["card", "padded"])
        self._badge.set_child(None)
        self._best.set_label("")
        if info:
            label_ = info["label"]
            self._badge.set_child(badge(label_))
            self._title.set_label(f"{self._sans[self.ply - 1]}: {BADGES[label_][2]} "
                                  f"({format_score(info['score'])})")
            before = (analysis["moves"][self.ply - 2]["score"] if self.ply > 1
                      else analysis["start"])
            reply = (analysis["moves"][self.ply]["best"]
                     if self.ply < len(analysis["moves"]) else None)
            why = explain(self._positions[self.ply - 1], last, info, before, reply)
            over = self._positions[self.ply].is_checkmate()  # nothing left to judge
            self._detail.set_label(why if over else (why + " " if why else "")
                                   + standing(info["score"]) + ".")
            if info["uci"] != info["best"] and info.get("line"):
                self._best.set_label(_("Best was {line}").format(
                    line=" ".join(info["line"])))
            if label_ in ("mistake", "miss", "blunder"):
                self._feedback.add_css_class("bad")
            elif label_ in ("brilliant", "great", "best"):
                self._feedback.add_css_class("good")
        else:
            self._title.set_label(_("Start position") if not self.ply
                                  else self._sans[self.ply - 1])
            self._detail.set_label(_("Step through the moves, or drag a piece.")
                                   if analysis else
                                   _("Analyze the game to see how good each move was."))
        score = (info["score"] if info else
                 analysis["start"] if analysis else {"cp": 0})
        self.eval_bar.set_visible(analysis is not None)
        self.eval_bar.show(score, not self.board.orientation)
        self.graph.current = self.ply
        self.graph.queue_draw()
        self.moves.mark(self.ply)

    def _render(self):
        analysis = self.game["analysis"]
        self._set_cards()
        labels = [m["label"] for m in analysis["moves"]] if analysis else None
        self.moves.show_moves(self._sans, self.ply, labels)
        outdated = bool(analysis) and analysis.get("version", 1) < VERSION
        self._analyze.set_visible(analysis is None or outdated)
        self._analyze.set_sensitive(True)
        self._analyze.set_label(_("Analyze Again for More Detail") if outdated
                                else _("Analyze This Game"))
        for widget in (self._graph_card, self._previous_key, self._next_key):
            widget.set_visible(analysis is not None)
        while child := self._summary.get_first_child():
            self._summary.remove(child)
        if analysis:
            scores = [analysis["start"]] + [m["score"] for m in analysis["moves"]]
            self.graph.values = [win_percent(s) for s in scores]
            self.graph.marks = {i + 1: m["label"] for i, m in enumerate(analysis["moves"])
                                if m["label"] in KEY}
            self._summarize(analysis)
        self.go(self.ply)

    def _summarize(self, analysis):
        """Accuracy, then how many moves of each kind each player made."""
        grid = Gtk.Grid(column_spacing=12, row_spacing=6, css_classes=["card", "padded"])
        names = [self.game["white"], self.game["black"]]
        cell = lambda text, *classes: label(text, *classes, xalign=0.5, wrap=False,
                                            ellipsize=3, max_width_chars=12)
        for column, name in enumerate(names):
            grid.attach(cell(name, "heading"), 2 * column, 0, 1, 1)
            accuracy = analysis["accuracy"]["white" if column == 0 else "black"]
            grid.attach(cell("–" if accuracy is None else f"{accuracy}%", "title-2"),
                        2 * column, 1, 1, 1)
            grid.attach(cell(_("accuracy"), "dimmed", "caption"), 2 * column, 2, 1, 1)
        row = 3
        for kind in LABELS:
            counts = [sum(m["label"] == kind for m in analysis["moves"][start::2])
                      for start in (0, 1)]
            if self._positions[0].turn == chess.BLACK:
                counts.reverse()
            for column, count in enumerate(counts):
                grid.attach(cell(str(count), "title-4"), 2 * column, row, 1, 1)
            middle = Gtk.Box(spacing=8)
            middle.append(badge(kind))
            middle.append(label(BADGES[kind][2], wrap=False))
            grid.attach(middle, 1, row, 1, 1)
            row += 1
        grid.set_column_homogeneous(False)
        for stage in PHASES:
            values = {chess.WHITE: [], chess.BLACK: []}
            for ply, info in enumerate(analysis["moves"]):
                before = self._positions[ply]
                if phase(before, ply) == stage:
                    values[before.turn].append(move_accuracy(info["drop"]))
            for column, color in enumerate((chess.WHITE, chess.BLACK)):
                text = (f"{round(sum(values[color]) / len(values[color]))}%"
                        if values[color] else "–")
                grid.attach(cell(text, "dimmed"), 2 * column, row, 1, 1)
            grid.attach(label(PHASE_NAMES[stage], "dimmed", xalign=0.5), 1, row, 1, 1)
            row += 1
        grid.set_halign(Gtk.Align.FILL)
        grid.get_child_at(0, 0).set_hexpand(True)
        grid.get_child_at(2, 0).set_hexpand(True)
        self._summary.append(grid)

    def analyze(self):
        engine_path = self.window.engine_path()
        if not engine_path or not self.window.engine_allowed():
            return
        self._analyze.set_sensitive(False)
        depth = self.window.settings["depth"] + 2  # one game: afford to look deeper

        def progress(done, total):
            # Engine help during a live game is cheating, so hold while one runs.
            while self.window.live_games and not self._stop.is_set():
                self._stop.wait(1)
            on_main(self._analyze.set_label,
                    _("Analyzing move {done} of {total}").format(done=done, total=total))

        def work():
            engine = open_engine(engine_path)
            try:
                engine.configure({"Threads": max(1, self.window.settings["workers"]),
                                  "Hash": 128})
                return analyse_game(engine, self.game["pgn"], depth, progress, self._stop)
            finally:
                engine.close()

        def done(result):
            if result:
                self.window.store.save_analysis(self.game_id, result)
                self.game["analysis"] = result
                self.window.library.reload()
                self._render()

        def failed(error):
            self._render()
            self.window.toast(str(error))

        run_async(work, done, failed)
