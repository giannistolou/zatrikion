"""A two-sided chess clock with increment."""

import time

import chess


class Clock:
    def __init__(self, minutes, increment, now=time.monotonic):
        self.increment = increment * 1000
        self._left = {chess.WHITE: minutes * 60_000, chess.BLACK: minutes * 60_000}
        self._now = now
        self.running = None  # the colour whose time is going
        self.paused = False
        self._since = 0.0

    def remaining(self, color):
        left = self._left[color]
        if self.running == color and not self.paused:
            left -= (self._now() - self._since) * 1000
        return max(0, left)

    def _settle(self):
        if self.running is not None:
            self._left[self.running] = self.remaining(self.running)
        self._since = self._now()

    def start(self, color):
        self._settle()
        self.running, self.paused = color, False

    def press(self):
        """The side to move has moved: add its increment, start the other side."""
        if self.running is None or self.paused or self.flagged() is not None:
            return
        self._settle()
        self._left[self.running] += self.increment
        self.running = not self.running

    def pause(self):
        if self.running is not None and not self.paused:
            self._settle()
            self.paused = True

    def resume(self):
        if self.paused:
            self.paused = False
            self._since = self._now()

    def stop(self):
        self._settle()
        self.running, self.paused = None, False

    def flagged(self):
        """The colour that has run out of time, or None."""
        for color in (chess.WHITE, chess.BLACK):
            if self.remaining(color) <= 0:
                return color
        return None
