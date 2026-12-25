"""SQLite storage for imported games and their analysis."""

import json
import sqlite3
import threading

_COLUMNS = ("id", "source", "username", "white", "black", "white_rating",
            "black_rating", "result", "speed", "played", "pgn", "url", "opening")


class Store:
    def __init__(self, path):
        self._db = sqlite3.connect(path, check_same_thread=False)
        self._db.row_factory = sqlite3.Row
        self._lock = threading.Lock()
        with self._lock, self._db:
            self._db.execute(
                f"CREATE TABLE IF NOT EXISTS games ({', '.join(_COLUMNS)}, "
                "analysis TEXT, accuracy_white REAL, accuracy_black REAL, "
                "PRIMARY KEY (id))")
            self._db.execute("CREATE INDEX IF NOT EXISTS by_date ON games (played)")

    def add(self, records):
        """Insert new games, keep existing ones. Returns how many were new."""
        if not records:
            return 0
        sql = (f"INSERT OR IGNORE INTO games ({', '.join(_COLUMNS)}) VALUES "
               f"({', '.join('?' * len(_COLUMNS))})")
        with self._lock, self._db:
            before = self._db.total_changes
            self._db.executemany(sql, [[r[c] for c in _COLUMNS] for r in records])
            return self._db.total_changes - before

    def latest(self, source, username):
        with self._lock:
            return self._db.execute(
                "SELECT MAX(played) FROM games WHERE source = ? AND username = ?",
                (source, username.lower())).fetchone()[0]

    def list(self, search=""):
        """Newest first, without PGN or analysis text."""
        sql = ("SELECT id, source, username, white, black, white_rating, black_rating, "
               "result, speed, played, opening, accuracy_white, accuracy_black, "
               "analysis IS NOT NULL AS analysed FROM games")
        args = []
        if search:
            sql += " WHERE white LIKE ? OR black LIKE ? OR opening LIKE ?"
            args = [f"%{search}%"] * 3
        with self._lock:
            return self._db.execute(sql + " ORDER BY played DESC", args).fetchall()

    def get(self, game_id):
        with self._lock:
            row = self._db.execute("SELECT * FROM games WHERE id = ?",
                                   (game_id,)).fetchone()
        if row is None:
            return None
        game = dict(row)
        game["analysis"] = json.loads(game["analysis"]) if game["analysis"] else None
        return game

    def everything(self):
        """All games, with the analysis where there is one."""
        with self._lock:
            rows = self._db.execute(
                "SELECT id, source, username, white, black, white_rating, black_rating, "
                "result, speed, played, pgn, opening, analysis FROM games").fetchall()
        return [{**dict(r), "analysis": json.loads(r["analysis"]) if r["analysis"]
                 else None} for r in rows]

    def analysed(self):
        with self._lock:
            rows = self._db.execute(
                "SELECT id, username, white, black, pgn, opening, played, analysis "
                "FROM games WHERE analysis IS NOT NULL").fetchall()
        return [{**dict(r), "analysis": json.loads(r["analysis"])} for r in rows]

    def count(self, source, username):
        with self._lock:
            return self._db.execute(
                "SELECT COUNT(*) FROM games WHERE source = ? AND username = ?",
                (source, username.lower())).fetchone()[0]

    def pending(self):
        with self._lock:
            return [r[0] for r in self._db.execute(
                "SELECT id FROM games WHERE analysis IS NULL OR analysis NOT LIKE "
                "'{\"version\": 2,%' ORDER BY played DESC")]

    def recent_pending(self, limit):
        """Unanalyzed games among the newest `limit`, newest first."""
        with self._lock:
            return [r[0] for r in self._db.execute(
                "SELECT id FROM (SELECT id, analysis FROM games ORDER BY played DESC "
                "LIMIT ?) WHERE analysis IS NULL OR analysis NOT LIKE "
                "'{\"version\": 2,%'", (limit,))]

    def counts(self):
        """(games analyzed, games stored)"""
        with self._lock:
            row = self._db.execute(
                "SELECT COUNT(analysis), COUNT(*) FROM games").fetchone()
        return row[0], row[1]

    def brief(self, game_id):
        with self._lock:
            return self._db.execute(
                "SELECT accuracy_white, accuracy_black, analysis IS NOT NULL AS analysed "
                "FROM games WHERE id = ?", (game_id,)).fetchone()

    def save_analysis(self, game_id, analysis):
        with self._lock, self._db:
            self._db.execute(
                "UPDATE games SET analysis = ?, accuracy_white = ?, "
                "accuracy_black = ? WHERE id = ?",
                (json.dumps(analysis), analysis["accuracy"]["white"],
                 analysis["accuracy"]["black"], game_id))
