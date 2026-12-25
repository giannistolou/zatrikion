"""Lichess API client (https://lichess.org/api)."""

import urllib.parse

from .net import Stream, request, request_json

HOST = "https://lichess.org"
SCOPES = "board:play challenge:write puzzle:read puzzle:write"


class Lichess:
    def __init__(self, token=None, host=HOST):
        self.token = token
        self.host = host

    def _url(self, path, **params):
        params = {k: v for k, v in params.items() if v is not None}
        query = f"?{urllib.parse.urlencode(params)}" if params else ""
        return f"{self.host}{path}{query}"

    def _get(self, path, **params):
        return request_json(self._url(path, **params), token=self.token)

    def _post(self, path, **kwargs):
        return request_json(self._url(path), method="POST", token=self.token, **kwargs)

    # Account

    def account(self):
        return self._get("/api/account")

    def revoke(self):
        request(self._url("/api/token"), method="DELETE", token=self.token)

    # Board API

    def stream_events(self):
        return Stream(self._url("/api/stream/event"), token=self.token)

    def stream_game(self, game_id):
        return Stream(self._url(f"/api/board/game/stream/{game_id}"), token=self.token)

    def seek(self, minutes, increment, rated):
        """The seek stays open only while the returned stream is being read."""
        form = {"time": minutes, "increment": increment, "rated": str(rated).lower()}
        return Stream(self._url("/api/board/seek"), "POST", form, self.token, timeout=60)

    def seek_correspondence(self, days, rated):
        return self._post("/api/board/seek",
                          form={"days": days, "rated": str(rated).lower()})

    def challenge_ai(self, level, limit, increment, color="random"):
        return self._post("/api/challenge/ai", form={
            "level": level, "clock.limit": limit, "clock.increment": increment,
            "color": color})

    def challenge_user(self, username, limit, increment, rated):
        """Streams until the other player accepts or declines."""
        form = {"clock.limit": limit, "clock.increment": increment,
                "rated": str(rated).lower(), "keepAliveStream": "true"}
        path = f"/api/challenge/{urllib.parse.quote(username, safe='')}"
        return Stream(self._url(path), "POST", form, self.token, timeout=60)

    def move(self, game_id, uci):
        self._post(f"/api/board/game/{game_id}/move/{uci}")

    def resign(self, game_id):
        self._post(f"/api/board/game/{game_id}/resign")

    def abort(self, game_id):
        self._post(f"/api/board/game/{game_id}/abort")

    def draw(self, game_id, accept=True):
        self._post(f"/api/board/game/{game_id}/draw/{'yes' if accept else 'no'}")

    def takeback(self, game_id, accept=True):
        self._post(f"/api/board/game/{game_id}/takeback/{'yes' if accept else 'no'}")

    def claim_victory(self, game_id):
        self._post(f"/api/board/game/{game_id}/claim-victory")

    # Puzzles

    def puzzle_daily(self):
        return self._get("/api/puzzle/daily")

    def puzzle_next(self, difficulty="normal"):
        return self._get("/api/puzzle/next", difficulty=difficulty)

    def puzzle_batch(self, difficulty="normal"):
        data = self._get("/api/puzzle/batch/mix", nb=1, difficulty=difficulty)
        return data["puzzles"][0]

    def puzzle_solve(self, puzzle_id, win, rated=True):
        return self._post("/api/puzzle/batch/mix", body={
            "solutions": [{"id": puzzle_id, "win": win, "rated": rated}]})

    # Game export

    def export_games(self, username, since=None):
        path = f"/api/games/user/{urllib.parse.quote(username, safe='')}"
        url = self._url(path, pgnInJson="true", opening="true", sort="dateAsc",
                        since=since)
        return Stream(url, token=self.token, timeout=90)

    def export_game(self, game_id):
        url = self._url(f"/game/export/{game_id}", pgnInJson="true", opening="true")
        return request_json(url, token=self.token)
