"""Which sound, if any, a change on the board should make."""


def sound_for(before, after, move):
    """"check", "capture" or "move" when `after` is `before` plus `move`.

    Anything else, such as stepping back or jumping through a game, is silent.
    """
    if move is None or move not in before.legal_moves:
        return None
    played = before.copy(stack=False)
    played.push(move)
    if played.board_fen() != after.board_fen():
        return None
    if after.is_check():
        return "check"
    if len(after.piece_map()) < len(before.piece_map()) + bool(move.drop):
        return "capture"
    return "move"
