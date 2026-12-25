"""The Lichess variants, as python-chess boards."""

import random

import chess
import chess.variant

from ..i18n import _

# Lichess variant keys, in the order they are offered.
NAMES = {
    "standard": _("Standard"), "chess960": "Chess960", "crazyhouse": "Crazyhouse",
    "antichess": "Antichess", "atomic": "Atomic", "horde": "Horde",
    "kingOfTheHill": "King of the Hill", "racingKings": "Racing Kings",
    "threeCheck": "Three-check",
}
_CLASSES = {
    "crazyhouse": chess.variant.CrazyhouseBoard,
    "antichess": chess.variant.AntichessBoard,
    "atomic": chess.variant.AtomicBoard,
    "horde": chess.variant.HordeBoard,
    "kingOfTheHill": chess.variant.KingOfTheHillBoard,
    "racingKings": chess.variant.RacingKingsBoard,
    "threeCheck": chess.variant.ThreeCheckBoard,
}


def new_board(key="standard", fen="startpos"):
    """A board for a Lichess game, from its variant key and starting position."""
    cls = _CLASSES.get(key, chess.Board)
    chess960 = key == "chess960"
    if not fen or fen == "startpos":
        return cls()
    return cls(fen, chess960=chess960)


def start_board(key):
    """A board for a new game here. Chess960 gets a random starting position."""
    if key == "chess960":
        return chess.Board.from_chess960_pos(random.randrange(960))
    return new_board(key)


def plays_like_chess(key):
    """True when captured material and Stockfish review make sense."""
    return key in ("standard", "chess960", "fromPosition")
