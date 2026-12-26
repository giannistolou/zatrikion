"""Game screens: live on Lichess, or against Stockfish on this computer."""

import datetime
import threading
import time
import uuid

import chess
import chess.pgn
from gi.repository import Adw, Gio, GLib, Gtk

from ..core import localplay, variants
from ..core.analysis import open_engine
from ..i18n import _
from . import ds, sounds
from .board import Board
from .celebrate import ResultOverlay
from .chat import Chat
from .players import MoveList, PlayerCard
from .util import on_main, run_async
from .widgets import BoardColumn, Split, button, icon_button, label, page

NO_CLOCK = 2147483647  # Lichess sends this for games without a clock

STATUS = {
    "mate": _("Checkmate"), "resign": _("Resignation"), "stalemate": _("Stalemate"),
    "timeout": _("A player left"), "outoftime": _("Time ran out"),
    "draw": _("Draw"), "aborted": _("Game aborted"), "noStart": _("Game not started"),
    "variantEnd": _("Game over"),
}


def format_clock(milliseconds):
    seconds = max(0, milliseconds) / 1000
    if seconds >= 3600:
        return f"{int(seconds // 3600)}:{int(seconds % 3600 // 60):02d}:{int(seconds % 60):02d}"
    if seconds < 20:
        return f"0:{seconds:04.1f}"
    return f"{int(seconds // 60)}:{int(seconds % 60):02d}"


class GameView:
    """Board, two player cards, moves and buttons. You can step back and return."""

    def __init__(self, window, title, header=()):
        self.window = window
        self.color = chess.WHITE
        self.over = False
        self._position = chess.Board()
        self._viewing = None  # half-moves shown, or None for the live position

        self.board = Board(self._move)
        self.cards = [PlayerCard(), PlayerCard()]  # opponent, you
        self.overlay = ResultOverlay(self.board)
        column = BoardColumn((self.cards[0],), self.overlay, (self.cards[1],))

        panel = ds.box(gap=ds.S3)
        self.status = label("", "card", "padded")
        panel.append(self.status)
        self._offer = ds.box(gap=ds.S2, visible=False, css_classes=["card", "padded"])
        panel.append(self._offer)
        self.moves = MoveList(self._view)
        self.panel = panel
        panel.append(ds.box(self.moves, css_classes=["card", "padded"], vexpand=True))
        steps = ds.box(horizontal=True, gap=ds.S2, halign=Gtk.Align.CENTER)
        for icon, text, delta in (
                ("go-first-symbolic", _("First move"), -10000),
                ("go-previous-symbolic", _("Previous move"), -1),
                ("go-next-symbolic", _("Next move"), 1),
                ("go-last-symbolic", _("Back to the Game"), 10000)):
            steps.append(icon_button(icon, text, lambda d=delta: self._step(d)))
        panel.append(steps)
        self.actions = ds.box(gap=ds.S2)
        panel.append(self.actions)
        self.page = page(title, Split(column, panel), header)

    # Looking back

    def _plies(self):
        return len(self._position.move_stack)

    def _step(self, delta):
        shown = self._plies() if self._viewing is None else self._viewing
        self._view(shown + delta)

    def _view(self, ply):
        ply = max(0, min(ply, self._plies()))
        self._viewing = None if ply == self._plies() else ply
        self.draw()

    def draw(self):
        """Show the current position, or the earlier one being looked at."""
        position = self._position
        if self._viewing is not None:
            position = self._position.copy()
            while len(position.move_stack) > self._viewing:
                position.pop()
        last = position.peek() if position.move_stack else None
        live = self._viewing is None and not self.over
        self.board.orientation = self.orientation()
        movable = self.movable() if live else None
        self.board.show_position(position, last, movable)
        for card in self.cards:
            drop = self.board.hold if card.colour == movable else None
            card.set_position(position, live, drop)
        replay = self._position.root()
        sans = []
        for move in self._position.move_stack:
            sans.append(replay.san(move))
            replay.push(move)
        self.moves.show_moves(sans, len(position.move_stack))
        if self._viewing is None:
            self.moves.to_end()

    def orientation(self):
        return self.color

    def movable(self):
        return self.color

    def turn_text(self):
        position = self._position
        who = _("Your move.") if position.turn == self.color else _(
            "Waiting for your opponent.")
        if position.move_stack:
            previous = position.copy()
            move = previous.pop()
            colour = _("White") if previous.turn else _("Black")
            who += " " + _("{color} played {move}.").format(color=colour,
                                                             move=previous.san(move))
        return who

    def set_actions(self, *widgets):
        while child := self.actions.get_first_child():
            self.actions.remove(child)
        for widget in widgets:
            self.actions.append(widget)

    def celebrate(self, won, drawn, reason, actions):
        title = _("You won!") if won else _("Draw") if drawn else _("You lost")
        close = button(_("Look at the Board"), self.overlay.hide_card, "pill", "flat")
        self.overlay.show(title, reason, [*actions, close], won)
        self.status.set_label(f"{title} {reason}".strip())
        if not self.window.is_active():  # tell someone who is in another window
            note = Gio.Notification.new(title)
            note.set_body(reason)
            self.window.get_application().send_notification("result", note)

    def confirm_resign(self, resign):
        dialog = Adw.AlertDialog(heading=_("Resign this game?"),
                                 body=_("Your opponent wins."))
        dialog.add_response("cancel", _("Keep Playing"))
        dialog.add_response("resign", _("Resign"))
        dialog.set_response_appearance("resign", Adw.ResponseAppearance.DESTRUCTIVE)
        dialog.connect("response", lambda _d, r: r == "resign" and resign())
        dialog.present(self.window)


class LiveGame(GameView):
    """A game on Lichess."""

    def __init__(self, window, game_id):
        browser = button(_("Open on Lichess"), self._open_browser)
        super().__init__(window, _("Lichess game"), (browser,))
        self.game_id = game_id
        self._initial_fen = "startpos"
        self._state = None
        self._received = time.monotonic()
        self._stop = threading.Event()
        self._stream = None
        self._seen_running = False
        self._offer_kind = None
        self._details = {}  # variant, clock and opponent, for a rematch

        self._offer_text = label()
        self._offer.append(self._offer_text)
        answers = ds.box(horizontal=True, gap=ds.S2, homogeneous=True)
        answers.append(button(_("Accept"), lambda: self._answer(True), "suggested-action"))
        answers.append(button(_("Decline"), lambda: self._answer(False)))
        self._offer.append(answers)
        self._draw_button = button(_("Offer Draw"), self._offer_draw, "pill")
        self._abort_button = button(_("Abort Game"), self._abort, "pill")
        self._claim_button = button(_("Claim Victory"), self._claim, "pill", visible=False)
        self._resign_button = button(
            _("Resign"), lambda: self.confirm_resign(
                lambda: self._send(lambda: window.lichess.resign(game_id))),
            "pill", "destructive-action")
        self._review_button = button(_("Analyze This Game"), self._review, "pill",
                                     "suggested-action", visible=False)
        self._rematch_button = button(_("Rematch"), self._rematch, "pill", visible=False)
        self.set_actions(self._claim_button, self._draw_button, self._abort_button,
                         self._resign_button, self._rematch_button, self._review_button)
        self.chat = Chat(window, self._say, self._report)
        self.chat.set_visible(False)
        self.panel.insert_child_after(self.chat, self.moves.get_parent())
        self.status.set_label(_("Connecting to Lichess"))

        self._timer = GLib.timeout_add(100, self._tick)
        threading.Thread(target=self._listen, daemon=True).start()

    def close(self):
        self._stop.set()
        if self._stream:
            self._stream.close()
        if self._timer:
            GLib.source_remove(self._timer)
            self._timer = None

    def _open_browser(self):
        url = f"{self.window.lichess.host}/{self.game_id}"
        Gtk.UriLauncher(uri=url).launch(self.window, None, None)

    # Stream

    def _listen(self):
        """Reconnect until the game ends or the page closes."""
        delay = 1
        while not self._stop.is_set() and not self.over:
            self._stream = self.window.lichess.stream_game(self.game_id)
            if self._stop.is_set():
                break
            try:
                for event in self._stream:
                    delay = 1
                    on_main(self._handle, event)
            except Exception as error:
                on_main(self.status.set_label, str(error))
            self._stop.wait(delay)
            delay = min(delay * 2, 30)

    def _handle(self, event):
        kind = event.get("type")
        if kind == "gameFull":
            me = self.window.account_id
            self.color = (chess.BLACK if event.get("black", {}).get("id") == me
                          else chess.WHITE)
            self._initial_fen = event.get("initialFen", "startpos")
            self._read_details(event)
            for card, color in zip(self.cards, (not self.color, self.color)):
                player = event["white" if color else "black"]
                if "aiLevel" in player:
                    name = _("Lichess computer, level {level}").format(
                        level=player["aiLevel"])
                else:
                    name = player.get("name") or _("Anonymous")
                card.set_player(name, player.get("rating"), color)
            self._update(event["state"])
        elif kind == "gameState":
            self._update(event)
        elif kind == "chatLine" and event.get("room") == "player":
            self.chat.add(event.get("username", ""), event.get("text", ""))
        elif kind == "opponentGone" and not self.over:
            gone = event.get("gone")
            self._claim_button.set_visible(gone and event.get("claimWinInSeconds") == 0)
            if gone:
                self.status.set_label(_("Your opponent left the game."))

    def _read_details(self, event):
        variant = event.get("variant", {}).get("key", "standard")
        opponent = event.get("black" if self.color else "white", {})
        self._details = {
            "variant": variant, "rated": event.get("rated", False),
            "clock": event.get("clock"), "days": event.get("daysPerTurn"),
            "level": opponent.get("aiLevel"), "opponent": opponent.get("name"),
            "color": "black" if self.color else "white",  # colours swap
            "fen": None if self._initial_fen == "startpos"
            or variant not in ("fromPosition", "chess960") else self._initial_fen}
        if variant in variants.NAMES and variant != "standard":
            self.page.set_title(_("Lichess game") + " · " + variants.NAMES[variant])
        human = self._details["level"] is None and self._details["opponent"]
        self.chat.set_visible(bool(human))
        if human:
            self.chat.opponent = self._details["opponent"]
            run_async(lambda: self.window.lichess.chat_history(self.game_id),
                      self.chat.load, lambda error: None)  # history is optional

    def _say(self, text, failed):
        run_async(lambda: self.window.lichess.chat(self.game_id, text),
                  failed=lambda error: failed(str(error)))

    def _report(self):
        self._open_browser()

    def _variant(self):
        return self._details.get("variant", "standard")

    def _rematch(self):
        self._rematch_button.set_sensitive(False)
        self.window.play.rematch(self._details)

    def _update(self, state):
        self._state = state
        self._received = time.monotonic()
        position = variants.new_board(self._variant(), self._initial_fen)
        for uci in state.get("moves", "").split():
            position.push(position.parse_uci(uci))
        if len(position.move_stack) != self._plies():
            self._viewing = None  # a new move: come back to the game
        self._position = position
        was_over, self.over = self.over, state.get("status") not in ("created", "started")
        self.draw()

        theirs = "b" if self.color == chess.WHITE else "w"
        offer = None
        if not self.over and state.get(f"{theirs}draw"):
            offer = "draw"
        elif not self.over and state.get(f"{theirs}takeback"):
            offer = "takeback"
        self._offer_kind = offer
        self._offer.set_visible(offer is not None)
        if offer:
            self._offer_text.set_label(
                _("Your opponent offers a draw.") if offer == "draw"
                else _("Your opponent asks to take back a move."))

        early = self._plies() < 2
        for widget, visible in ((self._draw_button, not self.over and not early),
                                (self._resign_button, not self.over and not early),
                                (self._abort_button, not self.over and early),
                                (self._review_button,
                                 self.over and variants.plays_like_chess(self._variant()))):
            widget.set_visible(visible)
        if not self.over:
            self._seen_running = True
            self.status.set_label(self.turn_text())
        elif not was_over:
            self._claim_button.set_visible(False)
            self._finish(state)
        self._tick()

    def _finish(self, state):
        winner = state.get("winner")
        won = bool(winner) and (winner == "white") == (self.color == chess.WHITE)
        reason = STATUS.get(state.get("status"), "")
        self.window.game_finished(self.game_id)
        if state.get("status") in ("aborted", "noStart") or not self._seen_running:
            self.status.set_label(reason)
            return
        sounds.play("end")
        self._rematch_button.set_visible(True)
        actions = [button(_("Rematch"), self._rematch, "pill", "suggested-action")]
        if variants.plays_like_chess(self._variant()):
            actions.append(button(_("Analyze This Game"), self._review, "pill"))
        actions.append(button(_("New Game"), lambda: self.window.show_tab("play"), "pill"))
        self.celebrate(won, not winner, reason, actions)

    def _tick(self):
        if not self._state:
            return True
        running = None
        if not self.over and self._plies() >= 2:
            running = self._position.turn
        elapsed = (time.monotonic() - self._received) * 1000
        for card, color in zip(self.cards, (not self.color, self.color)):
            left = self._state.get("wtime" if color else "btime")
            clock = card.clock
            clock.set_visible(left is not None and left < NO_CLOCK)
            if left is None or left >= NO_CLOCK:
                continue
            clock.set_label(format_clock(left - (elapsed if running == color else 0)))
            if running == color:
                clock.add_css_class("running")
            else:
                clock.remove_css_class("running")
        return True

    # Actions

    def _send(self, action):
        run_async(action, failed=lambda error: self.window.toast(str(error)))

    def _move(self, move):
        position = self.board.board.copy()
        position.push(move)
        self.board.show_position(position, move, None)  # show it at once

        def failed(error):
            self.window.toast(str(error))
            if self._state:
                self._update(self._state)

        run_async(lambda: self.window.lichess.move(self.game_id, move.uci()),
                  failed=failed)

    def _answer(self, accept):
        kind = self._offer_kind
        self._offer.set_visible(False)
        action = (self.window.lichess.draw if kind == "draw"
                  else self.window.lichess.takeback)
        self._send(lambda: action(self.game_id, accept))

    def _offer_draw(self):
        self._send(lambda: self.window.lichess.draw(self.game_id))
        self.window.toast(_("Draw offered."))

    def _abort(self):
        self._send(lambda: self.window.lichess.abort(self.game_id))

    def _claim(self):
        self._send(lambda: self.window.lichess.claim_victory(self.game_id))

    def _review(self):
        self.window.review_lichess_game(self.game_id)


class LocalGame(GameView):
    """A game against Stockfish on this computer. Works offline."""

    def __init__(self, window, level, color, engine_path):
        super().__init__(window, _("Game on this computer"))
        self.level, self.color = level, color
        self._engine_path = engine_path
        self._engine = None
        self._lock = threading.Lock()
        self._turn = 0  # changes when a pending computer move must be dropped
        self._closed = False
        self._saved = None
        self.cards[0].set_player(_("Stockfish, level {level}").format(level=level),
                                 None, not color)
        self.cards[1].set_player(window.settings["lichess_user"] or _("You"), None, color)
        self._undo = button(_("Take Back"), self._take_back, "pill")
        self._resign = button(_("Resign"), lambda: self.confirm_resign(
            lambda: self._finish(resigned=True)), "pill", "destructive-action")
        self.set_actions(self._undo, self._resign)
        self._after_move()

    def close(self):
        self._closed = True
        self._turn += 1
        threading.Thread(target=self._quit_engine, daemon=True).start()

    def _quit_engine(self):
        with self._lock:
            if self._engine:
                self._engine.close()
                self._engine = None

    def _move(self, move):
        self._position.push(move)
        self._after_move()

    def _after_move(self):
        if self._position.is_game_over(claim_draw=True):
            self._finish()
            return
        self.draw()
        self.status.set_label(self.turn_text())
        self._undo.set_sensitive(self._plies() >= 2)
        if self._position.turn != self.color:
            self._think()

    def _think(self):
        turn, position = self._turn, self._position.copy()

        def work():
            with self._lock:
                if self._closed:
                    return None
                if not self._engine:
                    self._engine = open_engine(self._engine_path)
                return localplay.reply(self._engine, position, self.level)

        def done(move):
            if move and turn == self._turn and not self.over:
                self._position.push(move)
                self._viewing = None
                self._after_move()

        GLib.timeout_add(250, lambda: run_async(
            work, done, lambda error: self.window.toast(str(error))) and False)

    def _take_back(self):
        self._turn += 1
        for _i in range(2 if self._position.turn == self.color else 1):
            if self._position.move_stack:
                self._position.pop()
        self._viewing = None
        self._after_move()

    def _finish(self, resigned=False):
        self._turn += 1
        self.over = True
        sounds.play("end")
        self._viewing = None
        outcome = self._position.outcome(claim_draw=True)
        if resigned:
            winner, reason = not self.color, STATUS["resign"]
        else:
            winner = outcome.winner
            reason = (STATUS["mate"] if outcome.termination == chess.Termination.CHECKMATE
                      else STATUS["stalemate"]
                      if outcome.termination == chess.Termination.STALEMATE
                      else _("Drawn position"))
        self.draw()
        self._save(winner)
        review = button(_("Analyze This Game"),
                        lambda: self.window.open_review(self._saved), "pill",
                        "suggested-action")
        again = button(_("New Game"), lambda: self.window.show_tab("play"), "pill")
        self.set_actions(review, again)
        self.celebrate(winner == self.color, winner is None, reason,
                       [button(_("Analyze This Game"),
                               lambda: self.window.open_review(self._saved), "pill",
                               "suggested-action")])

    def _save(self, winner):
        """Keep the game with the others, so it can be analyzed."""
        me = self.window.settings["lichess_user"] or _("You")
        other = _("Stockfish level {level}").format(level=self.level)
        white, black = (me, other) if self.color else (other, me)
        result = "1/2-1/2" if winner is None else "1-0" if winner else "0-1"
        game = chess.pgn.Game.from_board(self._position)
        game.headers.update(White=white, Black=black, Result=result,
                            Date=datetime.date.today().strftime("%Y.%m.%d"))
        self._saved = f"local:{uuid.uuid4()}"
        self.window.store.add([{
            "id": self._saved, "source": "local", "username": me.lower(),
            "white": white, "black": black, "white_rating": None,
            "black_rating": None, "result": result, "speed": "computer",
            "played": int(time.time() * 1000), "pgn": str(game), "url": "",
            "opening": ""}])
        self.window.library.reload()
