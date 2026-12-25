"""Patterns across analyzed games: what goes wrong, when, and where to practise.

Everything here comes from Stockfish's review and plain chess rules.
"""

import io
import re
import statistics
from collections import defaultdict

import chess
import chess.pgn

from .analysis import VALUES, move_accuracy

KINDS = ("allowed_mate", "missed_mate", "hung_piece", "missed_material", "other")
PHASES = ("opening", "middlegame", "endgame")
DIGEST = 1  # raise when digest() changes, so saved ones are made again
_TERMINATION = re.compile(r'\[Termination "([^"]*)"\]')
_NOT_MOVES = re.compile(r"\{[^}]*\}|\[[^\]]*\]")
_MOVE = re.compile(r"(?<![\w.])(?:O-O(?:-O)?|[KQRBN]?[a-h]?[1-8]?x?[a-h][1-8](?:=[QRBN])?)")


def phase(board, ply):
    material = sum(VALUES[p.piece_type] for p in board.piece_map().values()
                   if p.piece_type not in (chess.PAWN, chess.KING))
    if material <= 26:
        return "endgame"
    return "opening" if ply < 20 else "middlegame"


def _wins_material(board, move):
    """True when the capture takes an undefended piece or a more valuable one."""
    if not board.is_capture(move):
        return False
    victim = board.piece_type_at(move.to_square) or chess.PAWN  # en passant
    if VALUES[victim] < 3:
        return False
    attacker = VALUES[board.piece_type_at(move.from_square)]
    defended = board.is_attacked_by(not board.turn, move.to_square)
    return not defended or VALUES[victim] > attacker


def _mates_for(score, color):
    return "mate" in score and score["white_wins"] == (color == chess.WHITE)


def kind_of(board, move, before, info, reply):
    """Name the mistake. `board` is the position before the move."""
    mover = board.turn
    if _mates_for(info["score"], not mover) and not _mates_for(before, not mover):
        return "allowed_mate"
    if _mates_for(before, mover) and not _mates_for(info["score"], mover):
        return "missed_mate"
    after = board.copy(stack=False)
    after.push(move)
    if reply:
        answer = chess.Move.from_uci(reply)
        if answer in after.legal_moves and _wins_material(after, answer):
            return "hung_piece"
    if info["best"]:
        best = chess.Move.from_uci(info["best"])
        if best in board.legal_moves and _wins_material(board, best):
            return "missed_material"
    return "other"


def user_color(game):
    for color, name in ((chess.WHITE, game["white"]), (chess.BLACK, game["black"])):
        if name.lower() == game["username"]:
            return color
    return None


def _opening_family(name):
    words = []
    for word in name.split():
        if word[:1].isdigit():
            break
        words.append(word.strip(":,"))
        if word.strip(":,") in ("Game", "Defense", "Defence", "Opening", "Gambit",
                                "Attack", "System") or word.endswith(":"):
            break
    return " ".join(words)


def first_moves(pgn):
    """The first move of each side, read without replaying the game."""
    return _MOVE.findall(_NOT_MOVES.sub(" ", pgn))[:2]


def digest(game):
    """Everything the stats need from one game. Replaying is slow, so the store
    keeps the result and each game is replayed once."""
    termination = _TERMINATION.search(game["pgn"])
    analysis = game.get("analysis")
    result = {
        "v": DIGEST, "first_moves": first_moves(game["pgn"]),
        "on_time": bool(termination and re.search(r"time forfeit|on time",
                                                  termination[1], re.I)),
        "accuracy": analysis["accuracy"] if analysis else None,
        "counts": analysis["counts"] if analysis else None,
        "replayed": False, "phases": {p: [0, 0] for p in PHASES},  # moves, accuracy sum
        "mistakes": [],
    }
    color = user_color(game)
    if color is None or not analysis:
        return result
    parsed = chess.pgn.read_game(io.StringIO(game["pgn"]))
    if parsed is None:
        return result
    result["replayed"] = True
    board = parsed.board()
    before = analysis["start"]
    records = analysis["moves"]
    for ply, (move, info) in enumerate(zip(parsed.mainline_moves(), records)):
        if board.turn == color:
            stage = phase(board, ply)
            result["phases"][stage][0] += 1
            result["phases"][stage][1] += move_accuracy(info["drop"])
            if info["label"] in ("mistake", "miss", "blunder"):
                reply = records[ply + 1]["best"] if ply + 1 < len(records) else None
                result["mistakes"].append({
                    "game_id": game["id"], "ply": ply, "fen": board.fen(),
                    "color": color, "played": info["san"], "uci": info["uci"],
                    "best": info["best"], "best_san": info["best_san"],
                    "reply": reply, "kind": kind_of(board, move, before, info, reply),
                    "phase": stage, "label": info["label"], "drop": info["drop"],
                    "opponent": game["black" if color else "white"],
                    "date": game["played"]})
        board.push(move)
        before = info["score"]
    return result


def compute(games):
    """games: dicts with white, black, username, opening, played, and either a
    saved digest or the pgn and analysis to make one from."""
    kinds = dict.fromkeys(KINDS, 0)
    moves_in = dict.fromkeys(PHASES, 0)
    errors_in = dict.fromkeys(PHASES, 0)
    accuracies, openings, mistakes = [], defaultdict(list), []
    for game in games:
        color = user_color(game)
        if color is None:
            continue
        saved = game.get("digest") or digest(game)
        if not saved["replayed"]:
            continue
        accuracy = saved["accuracy"]["white" if color else "black"]
        if accuracy is not None:
            accuracies.append((game["played"], accuracy))
            family = _opening_family(game.get("opening") or "")
            if family:
                openings[family].append(accuracy)
        for name, (moves, _sum) in saved["phases"].items():
            moves_in[name] += moves
        for mistake in saved["mistakes"]:
            kinds[mistake["kind"]] += 1
            errors_in[mistake["phase"]] += 1
            mistakes.append(mistake)
    accuracies.sort(reverse=True)
    values = [a for _date, a in accuracies]
    recent, older = values[:20], values[20:40]
    weakest = sorted(((statistics.fmean(v), name, len(v))
                      for name, v in openings.items() if len(v) >= 2))[:5]
    mistakes.sort(key=lambda m: (-m["drop"], -m["date"]))
    return {
        "games": len(values),
        "accuracy": round(statistics.fmean(values), 1) if values else None,
        "trend": (round(statistics.fmean(recent) - statistics.fmean(older), 1)
                  if len(older) >= 5 else None),
        "per_game": round(len(mistakes) / len(values), 1) if values else 0,
        "kinds": kinds,
        "phases": {p: {"errors": errors_in[p], "moves": moves_in[p],
                       "rate": round(100 * errors_in[p] / moves_in[p], 1)
                       if moves_in[p] else 0} for p in PHASES},
        "openings": [{"name": n, "accuracy": round(a, 1), "games": c}
                     for a, n, c in weakest],
        "mistakes": mistakes,
    }
