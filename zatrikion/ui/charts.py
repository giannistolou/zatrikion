"""Two small charts: a single-series line and a won/drawn/lost bar."""

from gi.repository import Gtk

from ..i18n import _
from . import style
from .widgets import label


class LineChart(Gtk.DrawingArea):
    """One series over time. Point at it to read a value."""

    LEFT, BOTTOM, TOP = 44, 22, 10

    def __init__(self, points, title, suffix=""):
        """points: [(x label, value)], evenly spaced."""
        super().__init__(height_request=200, hexpand=True)
        self.points, self.suffix = points, suffix
        self._hover = None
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
        width = self.get_width() - self.LEFT - 8
        fraction = min(1, max(0, (x - self.LEFT) / width))
        self._set_hover(round(fraction * (len(self.points) - 1)))

    def _draw(self, _area, context, width, height):
        colours = style.palette()
        values = [v for _x, v in self.points]
        low, high = min(values), max(values)
        pad = max((high - low) * 0.1, 1)
        low, high = low - pad, high + pad
        plot_w = width - self.LEFT - 8
        plot_h = height - self.BOTTOM - self.TOP

        def x_of(index):
            return self.LEFT + plot_w * (index / max(1, len(values) - 1))

        def y_of(value):
            return self.TOP + plot_h * (1 - (value - low) / (high - low))

        def text(string, x, y):
            context.set_source_rgb(*style.rgb(colours["on_surface_variant"]))
            context.move_to(x, y)
            context.show_text(string)

        context.select_font_face("Commissioner")
        context.set_font_size(11)
        context.set_line_width(1)
        for step in range(3):
            value = low + pad + (high - low - 2 * pad) * step / 2
            context.set_source_rgb(*style.rgb(colours["outline_variant"]))
            context.move_to(self.LEFT, y_of(value))
            context.line_to(width - 8, y_of(value))
            context.stroke()
            text(f"{value:.0f}{self.suffix}", 4, y_of(value) + 4)
        text(self.points[0][0], self.LEFT, height - 6)
        last = self.points[-1][0]
        text(last, width - 8 - context.text_extents(last).width, height - 6)

        context.set_source_rgb(*style.rgb(colours["primary"]))
        context.set_line_width(2)
        context.new_path()  # the labels left a current point behind
        for index, value in enumerate(values):
            context.line_to(x_of(index), y_of(value))
        context.stroke()
        marked = len(values) - 1 if self._hover is None else self._hover
        context.arc(x_of(marked), y_of(values[marked]), 4, 0, 6.2832)
        context.fill()
        caption = f"{self.points[marked][0]}: {values[marked]}{self.suffix}"
        wide = context.text_extents(caption).width
        x = min(max(self.LEFT, x_of(marked) - wide / 2), width - 8 - wide)
        context.set_source_rgb(*style.rgb(colours["on_surface"]))
        context.move_to(x, max(11, y_of(values[marked]) - 10))
        context.show_text(caption)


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
        head.append(label(_("{score}% score").format(score=score), "dim", wrap=False))
        self.append(head)
        bar = Gtk.DrawingArea(height_request=8)

        def draw(_area, context, width, height):
            colours = style.palette()
            shown = [(record[k], colours[c]) for k, c in (
                ("win", "success"), ("draw", "on_surface_variant"), ("loss", "danger"))
                if record[k]]
            space = width - 2 * (len(shown) - 1)
            x = 0
            for count, colour in shown:
                part = space * count / total
                context.set_source_rgb(*style.rgb(colour))
                context.rectangle(x, 0, part, height)
                context.fill()
                x += part + 2

        bar.set_draw_func(draw)
        self.append(bar)
        self.append(label(_("Won {w}, drawn {d}, lost {l}").format(
            w=record["win"], d=record["draw"], l=record["loss"]), "dim", "caption"))
