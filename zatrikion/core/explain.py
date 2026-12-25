"""Say in plain words what a move did. Rules only, no guessing."""

import chess

from ..i18n import _
from .insights import _wins_material, kind_of

NAMES = {chess.PAWN: _("pawn"), chess.KNIGHT: _("knight"), chess.BISHOP: _("bishop"),
         chess.ROOK: _("rook"), chess.QUEEN: _("queen"), chess.KING: _("king")}
ERRORS = ("inaccuracy", "mistake", "miss", "blunder")


def _piece_at(board, square):
    return NAMES[board.piece_type_at(square) or chess.PAWN]


def explain(board, move, info, before, reply):
    """board: the position before the move. reply: the best answer, in UCI."""
    after = board.copy(stack=False)
    after.push(move)
    side = _("White") if board.turn else _("Black")
    if after.is_checkmate():
        return _("Checkmate. The game ends here.")
    if info["label"] in ERRORS:
        kind = kind_of(board, move, before, info, reply)
        if kind == "allowed_mate":
            return _("This lets the opponent force checkmate.")
        if kind == "missed_mate":
            return _("{side} had a forced checkmate and missed it.").format(side=side)
        if kind == "hung_piece":
            square = chess.Move.from_uci(reply).to_square
            return _("This leaves the {piece} on {square} to be taken.").format(
                piece=_piece_at(after, square), square=chess.square_name(square))
        if kind == "missed_material":
            square = chess.Move.from_uci(info["best"]).to_square
            return _("There was a free {piece} to win on {square}.").format(
                piece=_piece_at(board, square), square=chess.square_name(square))
        if info["best"]:
            better = chess.Move.from_uci(info["best"])
            return _("Moving the {piece} to {square} was stronger.").format(
                piece=_piece_at(board, better.from_square),
                square=chess.square_name(better.to_square))
    if info["label"] == "brilliant":
        return _("A sound sacrifice: the piece can be taken, but it pays off.")
    if info["label"] == "great":
        return _("The only strong move here.")
    if board.is_castling(move):
        return _("Castling puts the king somewhere safer.")
    if board.is_capture(move):
        if _wins_material(board, move):
            return _("Wins the {piece}.").format(piece=_piece_at(board, move.to_square))
        return _("Takes the {piece}.").format(piece=_piece_at(board, move.to_square))
    if after.is_check():
        return _("Gives check.")
    home = chess.square_rank(move.from_square) == (0 if board.turn else 7)
    if home and board.piece_type_at(move.from_square) in (chess.KNIGHT, chess.BISHOP):
        return _("Brings the {piece} into the game.").format(
            piece=_piece_at(board, move.from_square))
    return ""
