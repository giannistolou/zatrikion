"""Import finished standard games from Lichess and Chess.com."""

import datetime
import io
import urllib.parse

import chess.pgn

from ..i18n import _
from .net import ApiError, request_json

CHESSCOM = "https://api.chess.com/pub/player"
_DRAWS = {"agreed", "repetition", "stalemate", "insufficient", "50move",
          "timevsinsufficient"}
_BATCH = 50


def account_exists(source, username):
    """False when the site has no such player. Network errors are raised."""
    name = urllib.parse.quote(username, safe="")
    url = (f"https://lichess.org/api/user/{name}" if source == "lichess"
           else f"{CHESSCOM}/{name.lower()}")
    try:
        request_json(url)
    except ApiError as error:
        if error.status == 404:
            return False
        raise
    return True


def lichess_ratings(username):
    """The player's current rating at every speed."""
    name = urllib.parse.quote(username, safe="")
    perfs = request_json(f"https://lichess.org/api/user/{name}").get("perfs", {})
    return {speed: perf["rating"] for speed, perf in perfs.items()
            if "rating" in perf and perf.get("games")}


def lichess_record(game, username):
    """Turn one Lichess export object into a database record, or None to skip."""
    if game.get("variant") not in ("standard", "fromPosition") or not game.get("pgn"):
        return None
    if game.get("status") in ("created", "started", "aborted", "noStart"):
        return None

    def player(color):
        info = game["players"][color]
        if "aiLevel" in info:
            return _("Stockfish level {level}").format(level=info["aiLevel"]), None
        return info.get("user", {}).get("name", _("Anonymous")), info.get("rating")

    white, white_rating = player("white")
    black, black_rating = player("black")
    winner = game.get("winner")
    return {
        "id": f"lichess:{game['id']}", "source": "lichess",
        "username": username.lower(), "white": white, "black": black,
        "white_rating": white_rating, "black_rating": black_rating,
        "result": {"white": "1-0", "black": "0-1"}.get(winner, "1/2-1/2"),
        "speed": game.get("speed", ""), "played": game["createdAt"],
        "pgn": game["pgn"], "url": f"https://lichess.org/{game['id']}",
        "opening": game.get("opening", {}).get("name", ""),
    }


def chesscom_record(game, username):
    if game.get("rules") != "chess" or not game.get("pgn"):
        return None
    white, black = game["white"], game["black"]
    if white["result"] == "win":
        result = "1-0"
    elif black["result"] == "win":
        result = "0-1"
    elif white["result"] in _DRAWS:
        result = "1/2-1/2"
    else:
        return None
    headers = chess.pgn.read_headers(io.StringIO(game["pgn"]))
    eco = (headers or {}).get("ECOUrl", "")
    return {
        "id": f"chesscom:{game.get('uuid') or game['url']}", "source": "chess.com",
        "username": username.lower(), "white": white["username"],
        "black": black["username"], "white_rating": white.get("rating"),
        "black_rating": black.get("rating"), "result": result,
        "speed": game.get("time_class", ""), "played": game["end_time"] * 1000,
        "pgn": game["pgn"], "url": game.get("url", ""),
        "opening": eco.rsplit("/", 1)[-1].replace("-", " "),
    }


def import_lichess(store, client, username, progress, stop):
    """Oldest first, so an interrupted import resumes where it left off."""
    latest = store.latest("lichess", username)
    # A month of overlap picks up correspondence games that finished late.
    since = latest - 30 * 86400 * 1000 if latest else None
    stream = client.export_games(username, since)
    added, batch = 0, []
    try:
        for game in stream:
            if stop.is_set():
                break
            record = lichess_record(game, username)
            if record:
                batch.append(record)
            if len(batch) >= _BATCH:
                added += store.add(batch)
                batch = []
                progress(added)
    finally:
        stream.close()
        added += store.add(batch)
        progress(added)
    return added


def import_chesscom(store, username, progress, stop):
    name = urllib.parse.quote(username.lower(), safe="")
    archives = request_json(f"{CHESSCOM}/{name}/games/archives").get("archives", [])
    latest = store.latest("chess.com", username)
    if latest:
        month = datetime.datetime.fromtimestamp(latest / 1000, datetime.timezone.utc)
        first = f"{month.year}/{month.month:02d}"
        archives = [url for url in archives if url[-7:] >= first]
    added = 0
    for url in archives:
        if stop.is_set():
            break
        games = request_json(url, timeout=90).get("games", [])
        records = [chesscom_record(g, username) for g in games]
        added += store.add([r for r in records if r])
        progress(added)
    return added
