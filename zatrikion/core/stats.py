"""Results, ratings and accuracy over any selection of games."""

import datetime
import io
import re
import statistics
from collections import Counter, defaultdict

import chess.pgn

from .analysis import move_accuracy
from .insights import PHASES, _opening_family, phase, user_color

PERIODS = (0, 30, 90, 365)  # days; 0 means everything
DAY_MS = 86400 * 1000
_TERMINATION = re.compile(r'\[Termination "([^"]*)"\]')
PARTS = ("night", "morning", "afternoon", "evening")
RECENT = 30  # games compared with the 30 before them
_NOT_MOVES = re.compile(r"\{[^}]*\}|\[[^\]]*\]")
_MOVE = re.compile(r"(?<![\w.])(?:O-O(?:-O)?|[KQRBN]?[a-h]?[1-8]?x?[a-h][1-8](?:=[QRBN])?)")


def select(games, days=0, speed="", source="", now_ms=0):
    since = now_ms - days * DAY_MS if days else 0
    return [g for g in games
            if g["played"] >= since and (not speed or g["speed"] == speed)
            and (not source or g["source"] == source)]


def outcome(game, color):
    if game["result"] == "1/2-1/2":
        return "draw"
    return "win" if (game["result"] == "1-0") == color else "loss"


def _score(record):
    total = sum(record.values())
    return round(100 * (record["win"] + record["draw"] / 2) / total) if total else None


def first_moves(pgn):
    """The first move of each side, read without replaying the game."""
    return _MOVE.findall(_NOT_MOVES.sub(" ", pgn))[:2]


def _mean(values):
    return statistics.fmean(values) if values else None


def progress(ratings, accuracies, blunders):
    """Better, worse or steady, from the newest games against the ones before.

    ratings: {(source, speed): [(time, rating)]}; the others are oldest first.
    """
    signals, score = [], 0
    if ratings:
        (source, speed), points = max(ratings.items(), key=lambda i: len(i[1]))
        if len(points) > 10:
            back = min(RECENT, len(points) - 1)
            change = points[-1][1] - points[-1 - back][1]
            score += (change > 25) - (change < -25)
            signals.append({"kind": "rating", "change": change, "games": back,
                            "source": source, "speed": speed})
    for kind, values, step in (("accuracy", accuracies, 2.0), ("blunders", blunders, 0.3)):
        half = min(RECENT, len(values) // 2)
        if half >= 5:
            change = _mean(values[-half:]) - _mean(values[-2 * half:-half])
            better = -change if kind == "blunders" else change
            score += (better > step) - (better < -step)
            signals.append({"kind": kind, "change": round(change, 1), "games": half})
    verdict = ("unknown" if not signals else "better" if score > 0
               else "worse" if score < 0 else "steady")
    return {"verdict": verdict, "signals": signals}


def compute(games):
    empty = lambda: {"win": 0, "draw": 0, "loss": 0}
    total = empty()
    colours = {"white": empty(), "black": empty()}
    opponents = {"stronger": empty(), "similar": empty(), "weaker": empty()}
    times = {part: empty() for part in PARTS}
    openings, opening_accuracy = defaultdict(empty), defaultdict(list)
    ratings = defaultdict(list)
    months = defaultdict(list)
    phases = {p: [] for p in PHASES}
    errors = Counter()
    lost_on_time = won_on_time = analysed = 0
    by_colour = {True: defaultdict(empty), False: defaultdict(empty)}
    opening_moves = {True: Counter(), False: defaultdict(Counter)}
    accuracies, blunders = [], []

    for game in sorted(games, key=lambda g: g["played"]):
        color = user_color(game)
        if color is None:
            continue
        side = "white" if color else "black"
        other = "black" if color else "white"
        result = outcome(game, color)
        when = datetime.datetime.fromtimestamp(game["played"] / 1000)
        total[result] += 1
        colours[side][result] += 1
        times[PARTS[when.hour // 6]][result] += 1
        mine, theirs = game[f"{side}_rating"], game[f"{other}_rating"]
        if mine:
            ratings[(game["source"], game["speed"])].append((game["played"], mine))
            if theirs:
                gap = theirs - mine
                group = ("stronger" if gap > 50 else
                         "weaker" if gap < -50 else "similar")
                opponents[group][result] += 1
        family = _opening_family(game.get("opening") or "")
        if family:
            openings[family][result] += 1
            by_colour[color][family][result] += 1
        moves = first_moves(game["pgn"])
        if color and moves:
            opening_moves[True][moves[0]] += 1
        elif not color and len(moves) > 1:
            opening_moves[False][moves[0]][moves[1]] += 1
        termination = _TERMINATION.search(game["pgn"])
        if termination and re.search(r"time forfeit|on time", termination[1], re.I):
            lost_on_time += result == "loss"
            won_on_time += result == "win"

        analysis = game.get("analysis")
        if not analysis:
            continue
        analysed += 1
        blunders.append(analysis["counts"][side]["blunder"])
        accuracy = analysis["accuracy"][side]
        if accuracy is not None:
            accuracies.append(accuracy)
            months[(when.year, when.month)].append(accuracy)
            if family:
                opening_accuracy[family].append(accuracy)
        errors.update(analysis["counts"][side])
        parsed = chess.pgn.read_game(io.StringIO(game["pgn"]))
        if parsed is None:
            continue
        board = parsed.board()
        for ply, (move, info) in enumerate(zip(parsed.mainline_moves(),
                                                analysis["moves"])):
            if board.turn == color:
                phases[phase(board, ply)].append(move_accuracy(info["drop"]))
            board.push(move)

    most_played = sorted(openings.items(), key=lambda i: -sum(i[1].values()))[:6]
    series = sorted(ratings.items(), key=lambda i: -len(i[1]))
    def table(records, limit=5):
        rows = sorted(records.items(), key=lambda i: -sum(i[1].values()))[:limit]
        return [{"name": name, "record": record, "score": _score(record),
                 "games": sum(record.values()),
                 "accuracy": (round(_mean(opening_accuracy[name]), 1)
                              if opening_accuracy[name] else None)}
                for name, record in rows]

    enough = [o for o in table(openings, 100) if o["games"] >= 5]
    replies = {first: counts.most_common(3) for first, counts in sorted(
        opening_moves[False].items(), key=lambda i: -sum(i[1].values()))[:2]}
    return {
        "progress": progress(ratings, accuracies, blunders),
        "as_white": table(by_colour[True]), "as_black": table(by_colour[False]),
        "best_opening": max(enough, key=lambda o: o["score"], default=None),
        "worst_opening": min(enough, key=lambda o: o["score"], default=None),
        "first_moves": opening_moves[True].most_common(4), "replies": replies,
        "games": sum(total.values()), "analysed": analysed, "total": total,
        "score": _score(total), "colours": colours, "opponents": opponents,
        "times": times, "lost_on_time": lost_on_time, "won_on_time": won_on_time,
        "ratings": [{"source": s, "speed": v, "points": p} for (s, v), p in series],
        "openings": [{"name": name, "record": record, "score": _score(record),
                      "accuracy": (round(statistics.fmean(opening_accuracy[name]), 1)
                                   if opening_accuracy[name] else None)}
                     for name, record in most_played],
        "months": [(f"{year}-{month:02d}", round(statistics.fmean(values), 1), len(values))
                   for (year, month), values in sorted(months.items())],
        "phase_accuracy": {p: round(statistics.fmean(v), 1) if v else None
                           for p, v in phases.items()},
        "errors_per_game": {k: round(errors[k] / analysed, 1) if analysed else 0
                            for k in ("inaccuracy", "mistake", "blunder")},
    }
