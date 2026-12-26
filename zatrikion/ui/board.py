"""The chess board: drawing, mouse, touch and keyboard input."""

import chess
import chess.svg
import gi

gi.require_version("Rsvg", "2.0")
from gi.repository import Adw, Gdk, Gtk, Pango, PangoCairo, Rsvg

from ..core.sound import sound_for
from ..i18n import _
from . import ds, sounds, style

LIGHT_SQUARE, DARK_SQUARE = "#F3E6D8", "#B08463"
FRAME = "#4B2F1E"
ANIMATION_MS = 220
PROMOTIONS = (chess.QUEEN, chess.ROOK, chess.BISHOP, chess.KNIGHT, chess.KING)

_pieces = {}


def rounded(context, x, y, width, height, radius):
    context.new_sub_path()
    context.arc(x + width - radius, y + radius, radius, -1.5708, 0)
    context.arc(x + width - radius, y + height - radius, radius, 0, 1.5708)
    context.arc(x + radius, y + height - radius, radius, 1.5708, 3.1416)
    context.arc(x + radius, y + radius, radius, 3.1416, 4.7124)
    context.close_path()


def draw_piece(context, piece, x, y, size):
    _draw_piece(context, piece, x, y, size)


def _piece_handle(piece):
    key = piece.symbol()
    if key not in _pieces:
        _pieces[key] = Rsvg.Handle.new_from_data(chess.svg.piece(piece).encode())
    return _pieces[key]


def _draw_piece(context, piece, x, y, size):
    area = Rsvg.Rectangle()
    area.x, area.y, area.width, area.height = x, y, size, size
    _piece_handle(piece).render_document(context, area)


class Board(Gtk.DrawingArea):
    def __init__(self, on_move=None):
        super().__init__(hexpand=True, vexpand=True, focusable=True,
                         accessible_role=Gtk.AccessibleRole.APPLICATION)
        self.set_size_request(280, 280)
        self.on_move = on_move
        self.board = chess.Board()
        self.orientation = chess.WHITE
        self.movable = None  # the colour the person may move, if any
        self.last_move = None
        self.arrow = None
        self.drop = None  # piece type waiting to be placed (Crazyhouse)
        self.badge = None  # (square, text, colour) marking the last move
        self._moving = []  # pieces sliding into place: (piece, from, to)
        self._progress = 1.0
        self._animation = Adw.TimedAnimation(
            widget=self, value_from=0, value_to=1, duration=ANIMATION_MS,
            easing=Adw.Easing.EASE_OUT_CUBIC,
            target=Adw.CallbackAnimationTarget.new(self._animate))
        self._selected = None
        self._drag = None  # (square, x, y)
        self._cursor = chess.E2
        self.set_draw_func(self._draw)
        self.update_property([Gtk.AccessibleProperty.LABEL],
                             [_("Chess board. Arrow keys choose a square, Enter selects.")])

        drag = Gtk.GestureDrag()
        drag.connect("drag-begin", self._drag_begin)
        drag.connect("drag-update", self._drag_update)
        drag.connect("drag-end", self._drag_end)
        self.add_controller(drag)
        keys = Gtk.EventControllerKey()
        keys.connect("key-pressed", self._key_pressed)
        self.add_controller(keys)

    def _animate(self, value):
        self._progress = value
        self.queue_draw()

    def show_position(self, board, last_move=None, movable=None, arrow=None,
                      badge=None, animate=True):
        changed = board.fen() != self.board.fen()
        if changed:
            sounds.play(sound_for(self.board, board, last_move))
            self._selected = self._drag = self.drop = None
            self._animation.pause()
            self._moving = self._slides(self.board, board) if animate else []
        self.badge = badge
        self.board = board.copy()
        self.last_move = last_move
        self.movable = movable
        self.arrow = arrow
        if changed and self._moving:
            self._progress = 0.0
            self._animation.play()  # skips itself when animations are off
        self.queue_draw()

    @staticmethod
    def _slides(old, new):
        """Pieces that moved between two nearby positions, for the animation."""
        before, after = old.piece_map(), new.piece_map()
        left = {s: p for s, p in before.items() if after.get(s) != p}
        came = {s: p for s, p in after.items() if before.get(s) != p}
        if len(came) > 2:
            return []  # a jump across the game: show it at once
        slides = []
        for target, piece in came.items():
            sources = [s for s, p in left.items() if p == piece]
            if sources:
                source = min(sources, key=lambda s: chess.square_distance(s, target))
                slides.append((piece, source, target))
                del left[source]
        return slides

    # Geometry

    def _layout(self):
        size = min(self.get_width(), self.get_height())
        frame = ds.S2
        inner = size - 2 * frame
        return ((self.get_width() - inner) / 2, (self.get_height() - inner) / 2,
                inner / 8)

    def _origin(self, square):
        left, top, side = self._layout()
        file, rank = chess.square_file(square), chess.square_rank(square)
        if self.orientation == chess.WHITE:
            return left + file * side, top + (7 - rank) * side
        return left + (7 - file) * side, top + rank * side

    def _square_at(self, x, y):
        left, top, side = self._layout()
        column, row = int((x - left) // side), int((y - top) // side)
        if not (0 <= column < 8 and 0 <= row < 8):
            return None
        if self.orientation == chess.WHITE:
            return chess.square(column, 7 - row)
        return chess.square(7 - column, row)

    # Drawing

    def _draw(self, _area, context, width, height):
        left, top, side = self._layout()
        size = side * 8
        frame = (min(width, height) - size) / 2
        context.save()
        context.set_source_rgb(*style.rgb(FRAME))
        rounded(context, left - frame, top - frame, size + 2 * frame,
                size + 2 * frame, 12)
        context.fill()
        rounded(context, left, top, size, size, 6)
        context.clip()
        checked = (self.board.king(self.board.turn) if self.board.is_check() else None)
        for square in chess.SQUARES:
            x, y = self._origin(square)
            light = (chess.square_file(square) + chess.square_rank(square)) % 2
            context.set_source_rgb(*style.rgb(LIGHT_SQUARE if light else DARK_SQUARE))
            context.rectangle(x, y, side + 0.5, side + 0.5)
            context.fill()
            highlighted = (self.last_move and square in
                           (self.last_move.from_square, self.last_move.to_square))
            if highlighted or square == self._selected:
                context.set_source_rgba(*style.rgb("#E9A93C"), 0.6)
                rounded(context, x + 2, y + 2, side - 4, side - 4, side * 0.16)
                context.fill()
            if square == checked:
                context.set_source_rgba(*style.rgb("#B6322B"), 0.65)
                context.arc(x + side / 2, y + side / 2, side * 0.48, 0, 6.2832)
                context.fill()
            self._draw_coordinates(context, square, x, y, side, light)

        dragged = self._drag[0] if self._drag else None
        sliding = ({target: source for _p, source, target in self._moving}
                   if self._progress < 1 else {})
        for square, piece in self.board.piece_map().items():
            if square != dragged and square not in sliding:
                _draw_piece(context, piece, *self._origin(square), side)
        for target, source in sliding.items():
            piece = self.board.piece_at(target)
            if piece:
                (x1, y1), (x2, y2) = self._origin(source), self._origin(target)
                _draw_piece(context, piece, x1 + (x2 - x1) * self._progress,
                            y1 + (y2 - y1) * self._progress, side)

        if self._selected is not None:
            targets = {m.to_square for m in self.board.legal_moves
                       if m.from_square == self._selected}
            for square in targets:
                x, y = self._origin(square)
                context.set_source_rgba(0.14, 0.09, 0.06, 0.3)
                context.new_path()
                if self.board.piece_at(square):
                    context.set_line_width(side * 0.08)
                    context.arc(x + side / 2, y + side / 2, side * 0.45, 0, 6.2832)
                    context.stroke()
                else:
                    context.arc(x + side / 2, y + side / 2, side * 0.15, 0, 6.2832)
                    context.fill()
        if self.drop:
            for square in {m.to_square for m in self.board.legal_moves
                           if m.drop == self.drop}:
                x, y = self._origin(square)
                context.new_path()
                context.set_source_rgba(0.14, 0.09, 0.06, 0.3)
                context.arc(x + side / 2, y + side / 2, side * 0.15, 0, 6.2832)
                context.fill()
        if self.arrow:
            context.new_path()
            self._draw_arrow(context, self.arrow, side)
        if self.has_focus() and self.get_root().get_focus_visible():
            x, y = self._origin(self._cursor)
            context.set_source_rgb(*style.accent())
            context.set_line_width(4)
            context.rectangle(x + 2, y + 2, side - 4, side - 4)
            context.stroke()
        if dragged is not None:
            piece = self.board.piece_at(dragged)
            if piece:
                _draw_piece(context, piece, self._drag[1] - side / 2,
                            self._drag[2] - side / 2, side)
        context.restore()
        if self.badge and self._progress >= 1:
            self._draw_badge(context, side)

    def _draw_badge(self, context, side):
        square, text, colour = self.badge
        x, y = self._origin(square)
        cx, cy, radius = x + side * 0.9, y + side * 0.1, side * 0.21
        context.new_path()
        context.arc(cx, cy, radius + 2, 0, 6.2832)
        context.set_source_rgb(1, 1, 1)
        context.fill()
        context.arc(cx, cy, radius, 0, 6.2832)
        context.set_source_rgb(*style.rgb(colour))
        context.fill()
        # Pango, not Cairo's own text: it finds a font that has ★, ✓ and ✗.
        layout = self.create_pango_layout(text)
        font = Pango.FontDescription("Sans Bold")
        font.set_absolute_size(radius * 1.2 * Pango.SCALE)
        layout.set_font_description(font)
        ink, _logical = layout.get_pixel_extents()
        context.move_to(cx - ink.width / 2 - ink.x, cy - ink.height / 2 - ink.y)
        context.set_source_rgb(1, 1, 1)
        PangoCairo.show_layout(context, layout)

    def _draw_coordinates(self, context, square, x, y, side, light):
        context.set_source_rgb(*style.rgb(DARK_SQUARE if light else LIGHT_SQUARE))
        context.select_font_face("sans-serif", 0, 1)
        context.set_font_size(max(9, min(12, side * 0.15)))
        bottom_rank, left_file = ((0, 0) if self.orientation == chess.WHITE else (7, 7))
        if chess.square_rank(square) == bottom_rank:
            context.move_to(x + side - 14, y + side - 6)
            context.show_text(chess.FILE_NAMES[chess.square_file(square)])
        if chess.square_file(square) == left_file:
            context.move_to(x + 5, y + 15)
            context.show_text(chess.RANK_NAMES[chess.square_rank(square)])

    def _draw_arrow(self, context, move, side):
        x1, y1 = (v + side / 2 for v in self._origin(move.from_square))
        x2, y2 = (v + side / 2 for v in self._origin(move.to_square))
        length = ((x2 - x1) ** 2 + (y2 - y1) ** 2) ** 0.5
        ux, uy = (x2 - x1) / length, (y2 - y1) / length
        head = side * 0.36
        bx, by = x2 - ux * head, y2 - uy * head
        context.set_source_rgba(*style.rgb("#278445"), 0.8)
        context.set_line_width(side * 0.14)
        context.move_to(x1, y1)
        context.line_to(bx, by)
        context.stroke()
        context.move_to(x2, y2)
        context.line_to(bx - uy * head * 0.6, by + ux * head * 0.6)
        context.line_to(bx + uy * head * 0.6, by - ux * head * 0.6)
        context.close_path()
        context.fill()

    # Input

    def _can_pick(self, square):
        piece = None if square is None else self.board.piece_at(square)
        return (piece is not None and piece.color == self.movable
                and self.board.turn == self.movable)

    def _choose(self, square):
        """Select a piece, or move the selected piece to this square."""
        if self.drop and square is not None:
            move = chess.Move(square, square, drop=self.drop)
            self.drop = None
            if self.movable == self.board.turn and move in self.board.legal_moves:
                self._play(move)
                self.queue_draw()
                return
        if self._selected is not None and square is not None:
            if self._try(self._selected, square):
                return
        self._selected = square if self._can_pick(square) else None
        self.queue_draw()

    def _try(self, origin, target):
        moves = [m for m in self.board.legal_moves
                 if m.from_square == origin and m.to_square == target]
        if not moves or self.movable != self.board.turn:
            return False
        self._selected = None
        if moves[0].promotion:
            self._ask_promotion(origin, target, [m.promotion for m in moves])
        else:
            self._play(moves[0])
        return True

    def hold(self, piece_type):
        """Pick up a captured piece; the next square chosen places it."""
        self.drop = None if self.drop == piece_type else piece_type
        self._selected = None
        self.queue_draw()

    def _play(self, move):
        self.queue_draw()
        if self.on_move:
            self.on_move(move)

    def _ask_promotion(self, origin, target, kinds):
        popover = Gtk.Popover()
        box = Gtk.Box(spacing=8)
        names = {chess.QUEEN: _("Queen"), chess.ROOK: _("Rook"),
                 chess.BISHOP: _("Bishop"), chess.KNIGHT: _("Knight"),
                 chess.KING: _("King")}
        for kind in (k for k in PROMOTIONS if k in kinds):
            button = Gtk.Button(label=names[kind])

            def chosen(_button, kind=kind):
                popover.popdown()
                self._play(chess.Move(origin, target, promotion=kind))

            button.connect("clicked", chosen)
            box.append(button)
        popover.set_child(box)
        popover.set_parent(self)
        x, y = self._origin(target)
        side = self._layout()[2]
        area = Gdk.Rectangle()
        area.x, area.y, area.width, area.height = int(x), int(y), int(side), int(side)
        popover.set_pointing_to(area)
        popover.connect("closed", lambda p: p.unparent())
        popover.popup()

    def _drag_begin(self, _gesture, x, y):
        self.grab_focus()
        square = self._square_at(x, y)
        self._pressed_selected = square is not None and square == self._selected
        if self._can_pick(square):
            self._selected = square
            self._drag = (square, x, y)
            self.queue_draw()
        else:
            self._choose(square)

    def _drag_update(self, gesture, dx, dy):
        if self._drag:
            _ok, x, y = gesture.get_start_point()
            self._drag = (self._drag[0], x + dx, y + dy)
            self.queue_draw()

    def _drag_end(self, gesture, dx, dy):
        if not self._drag:
            return
        origin = self._drag[0]
        self._drag = None
        _ok, x, y = gesture.get_start_point()
        target = self._square_at(x + dx, y + dy)
        if target is not None and target != origin:
            if not self._try(origin, target):
                self._selected = None
        elif self._pressed_selected:
            self._selected = None  # second click on the same piece lets go
        self.queue_draw()

    def _key_pressed(self, _controller, key, _code, _state):
        steps = {Gdk.KEY_Left: (-1, 0), Gdk.KEY_Right: (1, 0),
                 Gdk.KEY_Up: (0, 1), Gdk.KEY_Down: (0, -1)}
        if key in steps and self.movable is not None:
            flip = 1 if self.orientation == chess.WHITE else -1
            file = chess.square_file(self._cursor) + steps[key][0] * flip
            rank = chess.square_rank(self._cursor) + steps[key][1] * flip
            self._cursor = chess.square(max(0, min(7, file)), max(0, min(7, rank)))
            piece = self.board.piece_at(self._cursor)
            name = chess.square_name(self._cursor)
            if piece:
                name += " " + piece.unicode_symbol()
            self.update_property([Gtk.AccessibleProperty.DESCRIPTION], [name])
            self.queue_draw()
            return True
        if key in (Gdk.KEY_Return, Gdk.KEY_space) and self.movable is not None:
            self._choose(self._cursor)
            return True
        return False
