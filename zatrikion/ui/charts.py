"""Two small charts: a single-series line and a won/drawn/lost bar."""

from gi.repository import Adw, Gtk, Pango, PangoCairo

from ..i18n import _
from . import style
from .widgets import label


class LineChart(Gtk.DrawingArea):
    """One series over time. Point at it to read a value."""

    def __init__(self, points, title, suffix=""):
        """points: [(x label, value)], evenly spaced."""
        super().__init__(height_request=200, hexpand=True)
        self.points, self.suffix = points, suffix
        self._hover = None
        self._left = 44
        self.set_draw_func(self._draw)
        motion = Gtk.EventControllerMotion()
        motion.connect("motion", self._motion)
        motion.connect("leave", lambda _c: self._set_hover(None))
        self.add_controller(motion)
        values = [v for _x, v in points]
        self.update_property([Gtk.AccessibleProperty.LABEL], [
            _("{title}: from {first} to {last}, lowest {low}, highest {high}").format(
                title=title, first=values[0], last=values[-1], low=min(values),
                high=max(values))])

    def _set_hover(self, index):
        if index != self._hover:
            self._hover = index
            self.queue_draw()

    def _motion(self, _controller, x, _y):
        width = self.get_width() - self._left - 8
        fraction = min(1, max(0, (x - self._left) / width))
        self._set_hover(round(fraction * (len(self.points) - 1)))

    def _layout(self, string):
        """Text in the system font, at the size the person chose."""
        layout = self.create_pango_layout(string)
        attributes = Pango.AttrList()
        attributes.insert(Pango.attr_scale_new(0.82))
        layout.set_attributes(attributes)
        return layout

    def _draw(self, _area, context, width, height):
        ink = self.get_color()
        fg = ink.red, ink.green, ink.blue
        values = [v for _x, v in self.points]
        low, high = min(values), max(values)
        pad = max((high - low) * 0.1, 1)
        low, high = low - pad, high + pad
        steps = [low + pad + (high - low - 2 * pad) * step / 2 for step in range(3)]
        labels = [self._layout(f"{value:.0f}{self.suffix}") for value in steps]
        line = labels[0].get_pixel_size()[1]
        self._left = max(layout.get_pixel_size()[0] for layout in labels) + 12
        top, bottom = line + 6, line + 6
        plot_w = width - self._left - 8
        plot_h = height - bottom - top

        def x_of(index):
            return self._left + plot_w * (index / max(1, len(values) - 1))

        def y_of(value):
            return top + plot_h * (1 - (value - low) / (high - low))

        def text(layout, x, y, alpha=0.7):
            context.set_source_rgba(*fg, alpha)
            context.move_to(x, y)
            PangoCairo.show_layout(context, layout)

        context.set_line_width(1)
        for value, layout in zip(steps, labels):
            context.new_path()  # text leaves a current point behind
            context.set_source_rgba(*fg, 0.15)
            context.move_to(self._left, y_of(value))
            context.line_to(width - 8, y_of(value))
            context.stroke()
            text(layout, 4, y_of(value) - line / 2)
        text(self._layout(self.points[0][0]), self._left, height - line - 2)
        last = self._layout(self.points[-1][0])
        text(last, width - 8 - last.get_pixel_size()[0], height - line - 2)

        context.set_source_rgb(*style.accent())
        context.set_line_width(2)
        context.new_path()
        for index, value in enumerate(values):
            context.line_to(x_of(index), y_of(value))
        context.stroke()
        marked = len(values) - 1 if self._hover is None else self._hover
        context.arc(x_of(marked), y_of(values[marked]), 4, 0, 6.2832)
        context.fill()
        caption = self._layout(f"{self.points[marked][0]}: {values[marked]}{self.suffix}")
        wide = caption.get_pixel_size()[0]
        x = min(max(self._left, x_of(marked) - wide / 2), width - 8 - wide)
        text(caption, x, max(0, y_of(values[marked]) - line - 6), 1)


class ResultBar(Gtk.Box):
    """Won, drawn and lost as one bar, with the counts written under it."""

    def __init__(self, title, record):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=6,
                         margin_top=10, margin_bottom=10, margin_start=14, margin_end=14)
        total = sum(record.values())
        head = Gtk.Box(spacing=12)
        head.append(label(title, hexpand=True))
        score = round(100 * (record["win"] + record["draw"] / 2) / total)
        # xgettext:no-python-format
        head.append(label(_("{score}% score").format(score=score), "dimmed", wrap=False))
        self.append(head)
        bar = Gtk.DrawingArea(height_request=8)

        def draw(_area, context, width, height):
            ink = bar.get_color()
            colours = {"win": style.status(Adw.AccentColor.GREEN),
                       "draw": (ink.red, ink.green, ink.blue, 0.35),
                       "loss": style.status(Adw.AccentColor.RED)}
            shown = [(record[k], colours[k]) for k in ("win", "draw", "loss") if record[k]]
            space = width - 2 * (len(shown) - 1)
            x = 0
            for count, colour in shown:
                part = space * count / total
                context.set_source_rgba(*colour)
                context.rectangle(x, 0, part, height)
                context.fill()
                x += part + 2

        bar.set_draw_func(draw)
        self.append(bar)
        self.append(label(_("Won {w}, drawn {d}, lost {l}").format(
            w=record["win"], d=record["draw"], l=record["loss"]), "dimmed", "caption"))
