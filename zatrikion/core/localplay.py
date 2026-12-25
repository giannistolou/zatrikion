"""Stockfish as an opponent, for playing without a connection."""

import chess.engine

# (Stockfish skill level, search depth, seconds per move)
LEVELS = ((0, 1, 0.05), (2, 2, 0.1), (4, 3, 0.15), (7, 5, 0.2), (10, 7, 0.3),
          (13, 9, 0.4), (16, 12, 0.6), (20, 18, 1.0))


def reply(engine, board, level):
    """level: 1 to 8."""
    skill, depth, seconds = LEVELS[level - 1]
    engine.configure({"Skill Level": skill})
    return engine.play(board, chess.engine.Limit(depth=depth, time=seconds)).move
