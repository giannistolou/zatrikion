"""Rating history of your own accounts, from the imported games."""

import datetime

DAY_MS = 86400 * 1000
SPEEDS = ("bullet", "blitz", "rapid", "classical", "correspondence", "daily")
PERIODS = (7, 30, 90, 365)
ACTIVE_DAYS = 100  # the Play tab shows the speeds played since then


def series(games):
    """One entry for each site and speed, with its games oldest first."""
    found = {}
    for game in games:
        white = game["white"].lower() == game["username"]
        if not white and game["black"].lower() != game["username"]:
            continue
        mine = game["white_rating" if white else "black_rating"]
        if not mine:
            continue
        result = game["result"]
        score = 0.5 if result == "1/2-1/2" else float((result == "1-0") == white)
        theirs = game["black_rating" if white else "white_rating"]
        found.setdefault((game["source"], game["speed"]), []).append(
            (game["played"], mine, score, theirs))
    order = {speed: i for i, speed in enumerate(SPEEDS)}
    return [{"source": source, "speed": speed, "games": games}
            for (source, speed), games in sorted(
                found.items(), key=lambda i: (i[0][0] != "lichess",
                                              order.get(i[0][1], len(order))))]


def after_each_game(series, live):
    """Lichess exports the rating from before each game. The rating after a game
    is the one before the next, and after the newest it is the live one.

    live: {speed: rating} as Lichess reports it now.
    """
    result = []
    for entry in series:
        games = entry["games"]
        if entry["source"] == "lichess":
            after = [g[1] for g in games[1:]]
            after.append(live.get(entry["speed"], games[-1][1]))
            games = [(g[0], rating, *g[2:]) for g, rating in zip(games, after)]
        result.append(entry | {"games": games})
    return result


def active(series, now_ms):
    """The entries with at least one game in the last ACTIVE_DAYS."""
    since = now_ms - ACTIVE_DAYS * DAY_MS
    return [s for s in series if s["games"][-1][0] >= since]


def change(games, days, now_ms):
    """How the rating moved in the last `days`, and how those games went."""
    since = now_ms - days * DAY_MS
    recent = [g for g in games if g[0] >= since]
    if not recent:
        return {"change": 0, "games": 0, "score": None}
    start = len(games) - len(recent)
    base = games[start - 1][1] if start else recent[0][1]
    return {"change": games[-1][1] - base, "games": len(recent),
            "score": round(100 * sum(g[2] for g in recent) / len(recent))}


def milestones(games):
    wins = [g for g in games if g[2] == 1 and g[3]]
    streak = longest = 0
    for game in games:
        streak = streak + 1 if game[2] == 1 else 0
        longest = max(longest, streak)
    months = {}  # (year, month) -> [rating before it, rating at its end]
    previous = games[0][1]
    for played, rating, _score, _theirs in games:
        when = datetime.date.fromtimestamp(played / 1000)
        months.setdefault((when.year, when.month), [previous, rating])[1] = rating
        previous = rating
    month, (first, last) = max(months.items(), key=lambda m: m[1][1] - m[1][0])
    goal = (games[-1][1] // 100 + 1) * 100
    return {"best_win": max(wins, key=lambda g: g[3], default=None), "streak": longest,
            "best_month": (month, last - first) if last > first else None,
            "goal": goal, "to_goal": goal - games[-1][1]}
