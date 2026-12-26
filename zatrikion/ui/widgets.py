"""Layout shared by the game, puzzle and review screens."""

from gi.repository import Adw, Gdk, Gtk

from . import ds

BREAK = 760  # narrower than this, the panel goes under the board


def _area(x, y, width, height):
    area = Gdk.Rectangle()
    area.x, area.y, area.width, area.height = int(x), int(y), int(width), int(height)
    return area


def _height(widget, width):
    return widget.measure(Gtk.Orientation.VERTICAL, width)[1]


class BoardColumn(Gtk.Widget):
    """Board with rows above and below that keep exactly the board's width."""

    GAP = ds.S3

    def __init__(self, above=(), board=None, below=(), extra=0):
        """extra: width beside the board inside its row, such as an eval bar."""
        super().__init__()
        self._rows = [*above, board, *below]
        self._board = board
        self._extra = extra
        for row in self._rows:
            row.set_parent(self)
        self.connect("destroy", lambda _w: [r.unparent() for r in self._rows])

    def _visible(self):
        return [r for r in self._rows if r.get_visible()]

    def fixed(self, width):
        """Height taken by everything except the board."""
        return sum(_height(r, width) + self.GAP for r in self._visible()
                   if r is not self._board)

    def width_for(self, width, height):
        """The row width that lets the square board fill the given room."""
        narrowest = max(r.measure(Gtk.Orientation.HORIZONTAL, -1)[0]
                        for r in self._visible())
        side = max(280, min(width - self._extra, height - self.fixed(width)))
        return int(min(width, max(side + self._extra, narrowest)))

    def height_for(self, width):
        return int(width - self._extra + self.fixed(width))

    def do_measure(self, orientation, for_size):
        if orientation == Gtk.Orientation.HORIZONTAL:
            widest = max(r.measure(orientation, -1)[0] for r in self._visible())
            return widest, max(widest, 560), -1, -1
        height = self.height_for(for_size) if for_size > 0 else 600
        return 280, height, -1, -1

    def do_size_allocate(self, width, height, baseline):
        side = max(280, min(width - self._extra, height - self.fixed(width)))
        y = 0
        for row in self._visible():
            high = side if row is self._board else _height(row, width)
            row.size_allocate(_area(0, y, width, high), -1)
            y += high + self.GAP


class Stage(Gtk.Widget):
    """Board and panel as one centred group, the panel exactly as tall as the board
    column. Stacked, and scrolling, when narrow."""

    PADDING, GAP = ds.S5, ds.S6

    def __init__(self, board_column, panel, panel_width=ds.PANEL):
        super().__init__(hexpand=True, vexpand=True)
        self._column, self._panel, self._panel_width = board_column, panel, panel_width
        self._scroller = Gtk.ScrolledWindow(hscrollbar_policy=Gtk.PolicyType.NEVER,
                                            child=ds.pad(panel, ds.S5))
        self._narrow = False
        board_column.set_parent(self)
        self._scroller.set_parent(self)
        self.connect("destroy", lambda _w: (board_column.unparent(),
                                            self._scroller.unparent()))

    def do_get_request_mode(self):
        return Gtk.SizeRequestMode.HEIGHT_FOR_WIDTH

    def do_measure(self, orientation, for_size):
        if orientation == Gtk.Orientation.HORIZONTAL:
            return 320, 1000, -1, -1
        if 0 < for_size < BREAK:
            inner = for_size - 2 * ds.S3
            total = (self._column.height_for(inner) + self.GAP
                     + _height(self._panel, inner) + 2 * ds.S3)
            return total, total, -1, -1
        return 360, 600, -1, -1

    def do_size_allocate(self, width, height, baseline):
        pad = self.PADDING
        narrow = width < BREAK
        if narrow != self._narrow:
            self._narrow = narrow
            self._scroller.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.NEVER
                                      if narrow else Gtk.PolicyType.AUTOMATIC)
            # A narrow window has no room for margins inside margins.
            ds.pad(self._scroller.get_child().get_child(), 0 if narrow else ds.S5)
        if narrow:
            pad = ds.S3
            inner = width - 2 * pad
            high = self._column.height_for(inner)
            self._column.size_allocate(_area(pad, pad, inner, high), -1)
            below = pad + high + self.GAP
            self._scroller.size_allocate(_area(pad, below, inner,
                                               max(0, height - below - pad)), -1)
            return
        # Wider than usual when large text or long words need it.
        side = max(self._panel_width,
                   self._scroller.measure(Gtk.Orientation.HORIZONTAL, -1)[0])
        room = width - 2 * pad - self.GAP - side
        row = self._column.width_for(room, height - 2 * pad)
        high = min(height - 2 * pad, self._column.height_for(row))
        left = (width - row - self.GAP - side) / 2
        top = (height - high) / 2
        self._column.size_allocate(_area(left, top, row, high), -1)
        self._scroller.size_allocate(_area(left + row + self.GAP, top,
                                           side, high), -1)


class Split(Gtk.ScrolledWindow):
    def __init__(self, board_column, panel):
        super().__init__(hscrollbar_policy=Gtk.PolicyType.NEVER,
                         child=Stage(board_column, panel))


def page(title, child, header_end=()):
    """A navigation page with its own header bar."""
    view = Adw.ToolbarView()
    header = Adw.HeaderBar()
    for widget in header_end:
        header.pack_end(widget)
    view.add_top_bar(header)
    view.set_content(child)
    return Adw.NavigationPage(title=title, child=view)


def button(label, handler, *classes, **properties):
    widget = Gtk.Button(label=label, **properties)
    for name in classes:
        widget.add_css_class(name)
    widget.connect("clicked", lambda _button: handler())
    return widget


def icon_button(icon, text, handler, *classes):
    """icon: a symbolic icon name. The text is the tooltip and accessible label."""
    widget = button(None, handler, "circular", *classes, tooltip_text=text,
                    halign=Gtk.Align.CENTER, valign=Gtk.Align.CENTER)
    widget.set_icon_name(icon)
    widget.set_size_request(ds.TAP, ds.TAP)
    widget.update_property([Gtk.AccessibleProperty.LABEL], [text])
    return widget


def label(text="", *classes, **properties):
    properties.setdefault("xalign", 0)
    properties.setdefault("wrap", True)
    widget = Gtk.Label(label=text, **properties)
    for name in classes:
        widget.add_css_class(name)
    return widget
