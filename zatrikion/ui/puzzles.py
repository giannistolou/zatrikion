"""The Puzzles tab."""

from gi.repository import Adw, GLib, Gtk

from ..core.puzzle import Puzzle
from ..i18n import _
from . import ds
from .board import Board
from .util import run_async
from .widgets import BoardColumn, Split, button, label

THEMES = (("mix", _("Any")), ("fork", _("Fork")), ("pin", _("Pin")),
          ("skewer", _("Skewer")), ("mateIn1", _("Mate in 1")),
          ("mateIn2", _("Mate in 2")), ("hangingPiece", _("Hanging piece")),
          ("endgame", _("Endgame")), ("opening", _("Opening")),
          ("sacrifice", _("Sacrifice")))
DIFFICULTIES = ("easiest", "easier", "normal", "harder", "hardest")


class PuzzlesPage(Adw.Bin):
    def __init__(self, window):
        super().__init__()
        self.window = window
        self.puzzle = None
        self._failed = False
        self._request = 0
        self._loaded = False

        self.board = Board(self._move)

        self._heading = label(_("Lichess puzzles"), "title-1")
        self._info = label("", "dim")
        self._feedback = label("", "feedback")
        self._hint = button(_("Hint"), self._show_hint, "pill")
        self._solution = button(_("Show solution"), self._show_solution, "pill")
        hints = ds.box(self._hint, self._solution, horizontal=True, gap=ds.S2,
                       homogeneous=True)

        options = Gtk.ListBox(css_classes=["boxed-list"],
                              selection_mode=Gtk.SelectionMode.NONE)
        names = [_("Easiest"), _("Easier"), _("Normal"), _("Harder"), _("Hardest")]
        difficulty = Adw.ComboRow(
            title=_("Difficulty"), model=Gtk.StringList.new(names),
            selected=DIFFICULTIES.index(window.settings["puzzle_difficulty"]))
        difficulty.connect("notify::selected", lambda row, _param: window.settings.__setitem__(
            "puzzle_difficulty", DIFFICULTIES[row.get_selected()]))
        options.append(difficulty)
        self._rated = Adw.SwitchRow(title=_("Rated"),
                                    subtitle=_("Counts for your Lichess puzzle rating"))
        options.append(self._rated)

        themes = Gtk.FlowBox(selection_mode=Gtk.SelectionMode.NONE, row_spacing=ds.S1,
                             column_spacing=ds.S1, max_children_per_line=4)
        first = None
        for key, name in THEMES:
            chip = Gtk.ToggleButton(label=name, group=first,
                                    active=key == window.settings["puzzle_theme"])
            first = first or chip
            chip.connect("toggled", self._theme_picked, key)
            themes.append(chip)

        panel = ds.box(
            ds.box(self._heading, self._info, gap=ds.S1),
            ds.box(self._feedback,
                   button(_("Next puzzle"), self.load, "pill", "suggested-action"),
                   hints,
                   button(_("Daily puzzle"), lambda: self.load(daily=True), "pill")),
            ds.box(label(_("Theme"), "heading"), themes, gap=ds.S2),
            options,
            label(_("Puzzles come from Lichess and need a connection."), "dim", "caption"),
            gap=ds.S5)
        self.set_child(Split(BoardColumn(board=self.board), panel))
        self._info.set_visible(False)
        self._info.connect("notify::label", lambda w, _p: w.set_visible(bool(w.get_label())))
        self.connect("map", lambda _widget: self._loaded or self.load())
        self.set_signed_in(False)

    def _theme_picked(self, chip, key):
        if chip.get_active():
            self.window.settings["puzzle_theme"] = key
            self.load()

    def set_signed_in(self, signed_in):
        self._rated.set_sensitive(signed_in)
        self._rated.set_active(signed_in)

    def load(self, daily=False):
        self._loaded = True
        self._request += 1
        request = self._request
        client = self.window.lichess
        theme = self.window.settings["puzzle_theme"]
        difficulty = self.window.settings["puzzle_difficulty"]
        rated = self._rated.get_active() and client.token and not daily
        self._say(_("Loading"))
        self.board.movable = None

        def fetch():
            if daily:
                return Puzzle(client.puzzle_daily())
            if rated:
                return Puzzle(client.puzzle_batch(difficulty, theme))
            return Puzzle(client.puzzle_next(difficulty, theme))

        def done(puzzle):
            if request != self._request:
                return
            self.puzzle = puzzle
            self._failed = False
            self._is_rated = bool(rated)
            self.board.orientation = puzzle.color
            self._heading.set_label(_("White to play") if puzzle.color
                                    else _("Black to play"))
            self._theme = "mix" if daily else theme
            self._info.set_label(_("Daily puzzle") if daily
                                 else "" if theme == "mix" else dict(THEMES)[theme])
            self._say(_("Find the best move."))
            self._show()

        def failed(error):
            if request == self._request:
                self._loaded = False
                self._say(str(error), "bad")

        run_async(fetch, done, failed)

    def _say(self, text, tone=None):
        self._feedback.set_label(text)
        self._feedback.set_css_classes(["feedback"] + ([tone] if tone else []))

    def _show(self, arrow=None):
        puzzle = self.puzzle
        self.board.show_position(puzzle.board, puzzle.last_move,
                                 None if puzzle.solved else puzzle.color, arrow)
        self._hint.set_sensitive(not puzzle.solved)
        self._solution.set_sensitive(not puzzle.solved)

    def _report(self, win):
        """Lichess counts the first attempt only."""
        if not self._is_rated:
            return
        self._is_rated = False
        client, puzzle_id = self.window.lichess, self.puzzle.id

        def done(result):
            rounds = result.get("rounds") or [{}]
            change = rounds[0].get("ratingDiff")
            if change is not None:
                self._info.set_label(_("Rating {change}").format(change=f"{change:+d}"))

        theme = self._theme
        run_async(lambda: client.puzzle_solve(puzzle_id, win, theme=theme), done,
                  lambda error: self.window.toast(str(error)))

    def _move(self, move):
        puzzle = self.puzzle
        if not puzzle.try_move(move):
            self._failed = True
            self._report(False)
            self._say("✗ " + _("Not the best move. Try again."), "bad")
            self._show()
            return
        if puzzle.solved:
            self._done()
            return
        self._say("✓ " + _("Right. Keep going."), "good")
        self.board.show_position(puzzle.board, puzzle.last_move)
        request = self._request

        def reply():
            if request == self._request:
                puzzle.reply()
                if puzzle.solved:
                    self._done()
                else:
                    self._show()

        GLib.timeout_add(350, lambda: reply() and False)

    def _done(self):
        self._show()
        if not self._failed:
            self._report(True)
        self._info.set_label(_("Puzzle rating {rating}").format(rating=self.puzzle.rating))
        self._say("✓ " + _("Solved."), "good")

    def _show_hint(self):
        if self.puzzle and not self.puzzle.solved:
            self._failed = True
            self._report(False)
            square = self.puzzle.expected().from_square
            self.board._selected = square
            self.board.queue_draw()

    def _show_solution(self):
        if self.puzzle and not self.puzzle.solved:
            self._failed = True
            self._report(False)
            self._show(arrow=self.puzzle.expected())
