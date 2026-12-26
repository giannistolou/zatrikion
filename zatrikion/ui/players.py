"""Player cards, move badges and the move list shared by the game screens."""

import chess
from gi.repository import Adw, Gtk

from ..core.material import captured
from ..core.explain import NAMES
from ..i18n import _
from .board import draw_piece
from .widgets import button, label

BADGES = {"brilliant": ("!!", "#13807A", _("Brilliant")),
          "great": ("!", "#2A6FB0", _("Great")),
          "best": ("★", "#278445", _("Best")),
          "excellent": ("✓✓", "#4E8F3A", _("Excellent")),
          "good": ("✓", "#6F7F58", _("Good")),
          "inaccuracy": ("?!", "#9A6B00", _("Inaccuracy")),
          "mistake": ("?", "#B85A0E", _("Mistake")),
          "miss": ("✗", "#9A4C8C", _("Miss")),
          "blunder": ("??", "#B6322B", _("Blunder"))}
MARKED = ("brilliant", "great", "inaccuracy", "mistake", "miss", "blunder")


def badge(kind):
    symbol, _colour, name = BADGES[kind]
    widget = Gtk.Label(label=symbol, halign=Gtk.Align.CENTER, valign=Gtk.Align.CENTER,
                       tooltip_text=name, css_classes=["badge", f"badge-{kind}"])
    widget.update_property([Gtk.AccessibleProperty.LABEL], [name])
    return widget


class Captured(Gtk.DrawingArea):
    """The pieces this player has taken, smallest first."""

    SIZE = 22

    def __init__(self):
        super().__init__(content_height=self.SIZE, halign=Gtk.Align.START)
        self.pieces, self.colour = [], chess.BLACK
        self.set_draw_func(self._draw)

    def show(self, pieces, colour):
        self.pieces, self.colour = pieces, colour
        width, previous = 0, None
        for kind in pieces:
            width += 10 if kind == previous else 20
            previous = kind
        self.set_content_width(width + 6 if pieces else 0)
        self.update_property([Gtk.AccessibleProperty.LABEL], [
            _("Captured: {pieces}").format(pieces=", ".join(
                NAMES[k] for k in pieces) or _("nothing"))])
        self.queue_draw()

    def _draw(self, _area, context, _width, _height):
        # A light plate so dark pieces stay visible in the dark theme.
        if not self.pieces:
            return
        context.set_source_rgba(0.95, 0.9, 0.85, 0.9)
        context.rectangle(0, 1, self.get_content_width(), self.SIZE - 2)
        context.fill()
        x, previous = 2, None
        for index, kind in enumerate(self.pieces):
            if index:
                x += 10 if kind == previous else 20
            draw_piece(context, chess.Piece(kind, self.colour), x, 0, self.SIZE)
            previous = kind


class PlayerCard(Gtk.Box):
    def __init__(self):
        super().__init__(spacing=12, css_classes=["card", "player"])
        self._avatar = Adw.Avatar(size=40, show_initials=True)
        text = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2, hexpand=True,
                       valign=Gtk.Align.CENTER)
        self._name = Gtk.Label(xalign=0, ellipsize=3, css_classes=["heading"])
        self._meta = Gtk.Label(xalign=0, ellipsize=3, css_classes=["dimmed", "caption"])
        taken = Gtk.Box(spacing=8)
        self._taken = Captured()
        self._lead = Gtk.Label(css_classes=["caption", "dimmed"])
        taken.append(self._taken)
        taken.append(self._lead)
        self._rating = Gtk.Label(css_classes=["numeric", "dimmed"], valign=Gtk.Align.CENTER,
                                 visible=False)
        heading = Gtk.Box(spacing=8)
        heading.append(self._name)
        heading.append(self._rating)
        self._taken_row = taken
        self._pocket = Gtk.Box(spacing=4, visible=False)
        for widget in (heading, self._meta, taken, self._pocket):
            text.append(widget)
        self.clock = Gtk.Label(css_classes=["title-2", "numeric", "clock"],
                               valign=Gtk.Align.CENTER,
                               visible=False)
        for widget in (self._avatar, text, self.clock):
            self.append(widget)
        self.colour = chess.WHITE

    def set_player(self, name, rating, colour):
        self.colour = colour
        self._avatar.set_text(name)
        self._name.set_label(name)
        self._meta.set_label(_("White pieces") if colour else _("Black pieces"))
        self._rating.set_visible(bool(rating))
        if rating:
            self._rating.set_label(str(rating))
            self._rating.set_tooltip_text(_("Rating {rating}").format(rating=rating))

    def set_position(self, board, active, on_drop=None):
        """on_drop(piece_type): set when this player may place a pocket piece."""
        pockets = getattr(board, "pockets", None)
        plain = pockets is None and type(board) is chess.Board
        self._taken_row.set_visible(plain)
        self._pocket.set_visible(pockets is not None)
        if plain:
            by_white, by_black, lead = captured(board)
            self._taken.show(by_white if self.colour else by_black, not self.colour)
            ahead = lead if self.colour else -lead
            self._lead.set_label(f"+{ahead}" if ahead > 0 else "")
        if pockets is not None:
            self._show_pocket(pockets[self.colour],
                              on_drop if active and board.turn == self.colour else None)
        if active and board.turn == self.colour:
            self.add_css_class("turn")
        else:
            self.remove_css_class("turn")


    def _show_pocket(self, pocket, on_drop):
        while child := self._pocket.get_first_child():
            self._pocket.remove(child)
        for kind in (chess.PAWN, chess.KNIGHT, chess.BISHOP, chess.ROOK, chess.QUEEN):
            count = pocket.count(kind)
            if not count:
                continue
            symbol = chess.Piece(kind, self.colour).unicode_symbol()
            piece = button(f"{symbol} {count}", lambda k=kind: on_drop and on_drop(k),
                           "flat", sensitive=on_drop is not None,
                           tooltip_text=_("Place a {piece}").format(piece=NAMES[kind]))
            self._pocket.append(piece)


class MoveList(Gtk.ScrolledWindow):
    def __init__(self, on_pick=None, height=180):
        self._grid = Gtk.Grid(column_spacing=8, row_spacing=2)
        super().__init__(child=self._grid, min_content_height=height, vexpand=True,
                         hscrollbar_policy=Gtk.PolicyType.NEVER)
        self._on_pick = on_pick
        self._buttons = []

    def show_moves(self, sans, current, labels=None):
        """current: number of half-moves played in the shown position."""
        while child := self._grid.get_first_child():
            self._grid.remove(child)
        self._buttons = []
        for index, san in enumerate(sans):
            content = Gtk.Box(spacing=6, halign=Gtk.Align.CENTER)
            content.append(Gtk.Label(label=san))
            if labels and labels[index] in MARKED:
                content.append(badge(labels[index]))
            move = button(None, lambda i=index: self._on_pick and self._on_pick(i + 1),
                          "flat", "move", hexpand=True)
            move.set_child(content)
            row, column = divmod(index, 2)
            if column == 0:
                self._grid.attach(label(f"{row + 1}.", "dimmed", wrap=False), 0, row, 1, 1)
            self._grid.attach(move, column + 1, row, 1, 1)
            self._buttons.append(move)
        self.mark(current)

    def mark(self, current):
        for index, move in enumerate(self._buttons):
            if index == current - 1:
                move.add_css_class("current")
            else:
                move.remove_css_class("current")

    def to_end(self):
        def scroll():
            adjustment = self.get_vadjustment()
            adjustment.set_value(adjustment.get_upper())
            return False

        from gi.repository import GLib
        GLib.idle_add(scroll)
