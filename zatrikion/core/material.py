"""Which pieces each side has taken."""

import chess

from .analysis import VALUES

ORDER = (chess.PAWN, chess.KNIGHT, chess.BISHOP, chess.ROOK, chess.QUEEN)


def captured(board):
    """(taken by White, taken by Black, White's material lead) for this game."""
    taken = {chess.WHITE: [], chess.BLACK: []}
    replay = board.root()
    for move in board.move_stack:
        if replay.is_en_passant(move):
            taken[replay.turn].append(chess.PAWN)
        elif replay.is_capture(move):
            taken[replay.turn].append(replay.piece_type_at(move.to_square))
        replay.push(move)
    lead = sum(VALUES[p.piece_type] * (1 if p.color else -1)
               for p in board.piece_map().values() if p.piece_type != chess.KING)
    for pieces in taken.values():
        pieces.sort(key=ORDER.index)
    return taken[chess.WHITE], taken[chess.BLACK], lead
