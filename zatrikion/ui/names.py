"""Display names for codes that the sites and the database use."""

from ..i18n import _

_SPEEDS = {"ultraBullet": _("UltraBullet"), "bullet": _("Bullet"), "blitz": _("Blitz"),
           "rapid": _("Rapid"), "classical": _("Classical"),
           "correspondence": _("Correspondence"), "daily": _("Daily"),
           "computer": _("Against Stockfish")}


def speed_name(code):
    return _SPEEDS.get(code, code.capitalize())


def site_name(code):
    return {"lichess": "Lichess", "chess.com": "Chess.com",
            "local": _("This computer"), "pgn": "PGN"}.get(code, code)
