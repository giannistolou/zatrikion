"""The end-of-game card over the board, with one burst of confetti for a win."""

import math
import random

from gi.repository import Adw, Gtk

from .. import APP_ID
from .widgets import label

COLOURS = ((0.91, 0.66, 0.24), (0.42, 0.27, 0.18), (0.15, 0.52, 0.27),
           (0.71, 0.20, 0.17), (0.95, 0.87, 0.72))


class Confetti(Gtk.DrawingArea):
    def __init__(self):
        super().__init__(can_target=False, hexpand=True, vexpand=True)
        self._bits = []
        self._time = 1.0
        self.set_draw_func(self._draw)
        self._animation = Adw.TimedAnimation(
            widget=self, value_from=0, value_to=1, duration=2600,
            easing=Adw.Easing.LINEAR,
            target=Adw.CallbackAnimationTarget.new(self._step))

    def burst(self):
        if not Gtk.Settings.get_default().get_property("gtk-enable-animations"):
            return  # reduced motion
        self._bits = [(random.random(), random.uniform(-0.4, 0), random.uniform(0.9, 1.6),
                       random.uniform(-0.08, 0.08), random.uniform(5, 11),
                       random.choice(COLOURS), random.uniform(3, 12))
                      for _i in range(140)]
        self._animation.play()

    def _step(self, value):
        self._time = value
        self.queue_draw()

    def _draw(self, _area, context, width, height):
        if self._time >= 1:
            return
        for x, y, speed, drift, size, colour, spin in self._bits:
            context.save()
            context.translate((x + drift * math.sin(self._time * spin)) * width,
                              (y + speed * self._time * 1.3) * height)
            context.rotate(self._time * spin)
            context.set_source_rgb(*colour)
            context.rectangle(-size / 2, -size / 4, size, size / 2)
            context.fill()
            context.restore()


class ResultOverlay(Gtk.Overlay):
    """Wraps the board. show() pops the bear in once; Close brings the board back."""

    def __init__(self, board):
        super().__init__(child=board, hexpand=True, vexpand=True)
        self._confetti = Confetti()
        self._card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10,
                             halign=Gtk.Align.CENTER, valign=Gtk.Align.CENTER,
                             css_classes=["result-card"])
        self._bear = Gtk.Image(icon_name=APP_ID, pixel_size=96)
        self._title = label("", "title-1", xalign=0.5)
        self._detail = label("", "dimmed", xalign=0.5, justify=Gtk.Justification.CENTER)
        self._actions = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        for widget in (self._bear, self._title, self._detail, self._actions):
            self._card.append(widget)
        self._revealer = Gtk.Revealer(
            child=self._card, halign=Gtk.Align.CENTER, valign=Gtk.Align.CENTER,
            transition_type=Gtk.RevealerTransitionType.SWING_UP,
            transition_duration=350, visible=False)
        self.add_overlay(self._revealer)
        self.add_overlay(self._confetti)

    def show(self, title, detail, actions, won):
        self._title.set_label(title)
        self._detail.set_label(detail)
        while child := self._actions.get_first_child():
            self._actions.remove(child)
        for widget in actions:
            self._actions.append(widget)
        self._revealer.set_visible(True)
        self._revealer.set_reveal_child(True)
        if won:
            self._confetti.burst()

    def hide_card(self):
        self._revealer.set_reveal_child(False)
        self._revealer.set_visible(False)
