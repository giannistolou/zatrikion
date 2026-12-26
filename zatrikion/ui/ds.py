"""Spacing and the few layout helpers every screen uses."""

from gi.repository import Adw, Gtk

from .. import APP_ID

# Spacing, 8-point
S1, S2, S3, S4, S5, S6, S7 = 4, 8, 12, 16, 24, 32, 48
# Sizes
CONTROL, TAP, COLUMN, PANEL = 48, 44, 720, 360

def box(*children, gap=S3, horizontal=False, **properties):
    widget = Gtk.Box(spacing=gap, orientation=Gtk.Orientation.HORIZONTAL
                     if horizontal else Gtk.Orientation.VERTICAL, **properties)
    for child in children:
        widget.append(child)
    return widget


def row(*children, gap=S3):
    """Side by side, filling the width, wrapping when the words are long."""
    widget = Adw.WrapBox(child_spacing=gap, line_spacing=gap, justify=Adw.JustifyMode.FILL,
                         justify_last_line=True)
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
    content = pad(box(*children, gap=S6), S3)  # fits 360px in Greek
    scroller = Gtk.ScrolledWindow(hscrollbar_policy=Gtk.PolicyType.NEVER, vexpand=True,
                                  child=Adw.Clamp(maximum_size=COLUMN, child=content))
    scroller.content = content
    return scroller


def empty_state(title, line, action):
    """What is missing, what to do, one button."""
    action.set_halign(Gtk.Align.CENTER)
    return Adw.StatusPage(icon_name=APP_ID, title=title, description=line,
                          child=action, vexpand=True)
