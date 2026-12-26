"""Short sounds for moves and for the start and end of a game. Silent when GTK has no way to play audio."""

import os

from gi.repository import Gtk

_FOLDER = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(
    os.path.abspath(__file__)))), "data", "sounds")

enabled = True
_playing = {}  # keeps each stream alive while it sounds


def play(name):
    if not enabled or not name:
        return
    stream = Gtk.MediaFile.new_for_filename(os.path.join(_FOLDER, f"{name}.wav"))
    _playing[name] = stream
    stream.play()
