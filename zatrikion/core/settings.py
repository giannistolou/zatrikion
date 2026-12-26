"""Preferences in a JSON file. The Lichess token goes to the keyring, not here."""

import json
import os

DEFAULTS = {"lichess_user": "", "chesscom_user": "", "engine_path": "", "depth": 14,
            "workers": max(1, (os.cpu_count() or 2) // 2), "puzzle_difficulty": "normal",
            "coach_tool": "", "coach_allowed": [], "welcomed": False,
            "theme": "system", "local_level": 3,
            "auto_analyze": True, "analyze_older": True, "auto_count": 50,
            "show_chat": True, "sounds": True, "puzzle_theme": "mix", "variant": "standard",
            "lichess_ratings": {}, "quick_rated": True,
            "two_clock": 3, "two_flip": True, "clock_control": 3}


class Settings:
    def __init__(self, path):
        self._path = path
        self._values = dict(DEFAULTS)
        try:
            with open(path, encoding="utf-8") as file:
                self._values.update(json.load(file))
        except (OSError, ValueError):
            pass

    def __getitem__(self, key):
        return self._values[key]

    def __setitem__(self, key, value):
        if self._values.get(key) == value:
            return
        self._values[key] = value
        with open(self._path, "w", encoding="utf-8") as file:
            json.dump(self._values, file, indent=2)
