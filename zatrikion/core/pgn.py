"""Turn a pasted or opened PGN into a game that can be reviewed."""

import hashlib
import io
import time

import chess.pgn

from ..i18n import _


def record(text, now=None):
    """A database record for the first game in the text. Raises ValueError."""
    game = chess.pgn.read_game(io.StringIO(text.lstrip("\ufeff").strip()))
    if game is None or game.errors or not any(game.mainline_moves()):
        raise ValueError(_("This is not a readable PGN game."))
    variant = game.headers.get("Variant", "Standard").lower()
    if variant not in ("standard", "chess960", "from position"):
        raise ValueError(_("Only standard chess games can be analyzed."))
    pgn = str(game)

    def header(name, default):
        value = game.headers.get(name, "")
        return value if value not in ("", "?") else default

    def rating(name):
        value = game.headers.get(name, "")
        return int(value) if value.isdigit() else None

    return {
        "id": f"pgn:{hashlib.sha1(pgn.encode()).hexdigest()}", "source": "pgn",
        "username": "", "white": header("White", _("White")),
        "black": header("Black", _("Black")), "white_rating": rating("WhiteElo"),
        "black_rating": rating("BlackElo"), "result": header("Result", "*"),
        "speed": "", "played": now or int(time.time() * 1000), "pgn": pgn,
        "url": "", "opening": header("Opening", ""),
    }
