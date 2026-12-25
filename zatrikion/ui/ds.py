"""Brown Bear design system: tokens and the few components every screen uses.

Spacing, corners and sizes come from the system's foundations. Screens take
gaps from here and never type their own numbers.
"""

import os

import gi

gi.require_version("Rsvg", "2.0")
from gi.repository import Adw, Gtk, Rsvg

from .. import APP_ID

# Spacing, 8-point
S1, S2, S3, S4, S5, S6, S7 = 4, 8, 12, 16, 24, 32, 48
# Corners
XS, S, M, L, XL = 8, 12, 16, 20, 28
# Sizes
CONTROL, TAP, COLUMN, PANEL = 48, 44, 720, 360

_ICONS = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(
    os.path.abspath(__file__)))), "data", "lucide")


class Icon(Gtk.DrawingArea):
    """A Lucide icon in the current text colour, with the system's 1.75 stroke."""

    def __init__(self, name, size=24):
        super().__init__(content_width=size, content_height=size,
                         halign=Gtk.Align.CENTER, valign=Gtk.Align.CENTER,
                         accessible_role=Gtk.AccessibleRole.PRESENTATION)
        self._size = size
        self.set_name_(name)
        self.set_draw_func(self._draw)

    def set_name_(self, name):
        with open(os.path.join(_ICONS, f"{name}.svg"), encoding="utf-8") as file:
            self._source = file.read().replace('stroke-width="2"', 'stroke-width="1.75"')
        self.queue_draw()

    def _draw(self, _area, context, _width, _height):
        colour = self.get_color()
        value = "#%02x%02x%02x" % tuple(
            round(c * 255) for c in (colour.red, colour.green, colour.blue))
        svg = self._source.replace("currentColor", value)
        area = Rsvg.Rectangle()
        area.x, area.y, area.width, area.height = 0, 0, self._size, self._size
        Rsvg.Handle.new_from_data(svg.encode()).render_document(context, area)


def box(*children, gap=S3, horizontal=False, **properties):
    widget = Gtk.Box(spacing=gap, orientation=Gtk.Orientation.HORIZONTAL
                     if horizontal else Gtk.Orientation.VERTICAL, **properties)
    for child in children:
        widget.append(child)
    return widget


def pad(widget, amount):
    widget.set_margin_top(amount)
    widget.set_margin_bottom(amount)
    widget.set_margin_start(amount)
    widget.set_margin_end(amount)
    return widget


def column(*children):
    """The one content column every tab uses: same width, padding and rhythm."""
    content = pad(box(*children, gap=S6), S5)
    scroller = Gtk.ScrolledWindow(hscrollbar_policy=Gtk.PolicyType.NEVER, vexpand=True,
                                  child=Adw.Clamp(maximum_size=COLUMN, child=content))
    scroller.content = content
    return scroller


def empty_state(title, line, action):
    """Corner-28 tile: what is missing, what to do, one button."""
    heading = Gtk.Label(label=title, wrap=True, justify=Gtk.Justification.CENTER,
                        css_classes=["title-2"])
    text = Gtk.Label(label=line, wrap=True, justify=Gtk.Justification.CENTER,
                     css_classes=["dim"])
    action.set_halign(Gtk.Align.CENTER)
    tile = box(Gtk.Image(icon_name=APP_ID, pixel_size=72), heading, text, action,
               gap=S3, css_classes=["tile"], valign=Gtk.Align.CENTER)
    return pad(Adw.Clamp(maximum_size=480, child=tile, vexpand=True), S5)
