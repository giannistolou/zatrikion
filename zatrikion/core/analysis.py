"""Game review with a local Stockfish.

Winning chances and accuracy use the formulas Lichess publishes, so the numbers
are comparable, though not identical (search depth and weighting differ).
"""

import io
import math
import os
import shutil
import statistics
import threading

import chess
import chess.engine
import chess.pgn

from ..i18n import _

BLUNDER, MISTAKE, INACCURACY = 15.0, 10.0, 5.0  # win-percentage points lost
MATE_CP = 1000
VERSION = 2  # of the saved review; older ones lack move types and lines
LABELS = ("brilliant", "great", "best", "excellent", "good", "inaccuracy",
          "mistake", "miss", "blunder")
VALUES = {chess.PAWN: 1, chess.KNIGHT: 3, chess.BISHOP: 3, chess.ROOK: 5,
          chess.QUEEN: 9, chess.KING: 100}


def find_engine(configured=""):
    for path in (configured, os.environ.get("STOCKFISH", ""),
                 shutil.which("stockfish") or "", "/app/bin/stockfish",
                 "/usr/games/stockfish"):
        if path and os.path.isfile(path) and os.access(path, os.X_OK):
            return path
    return None


def open_engine(path):
    return chess.engine.SimpleEngine.popen_uci(path)


def win_percent(score):
    """White's winning chances (0 to 100) from a {'cp'} or {'mate'} score."""
    if "mate" in score:
        cp = MATE_CP if score["white_wins"] else -MATE_CP
    else:
        cp = max(-MATE_CP, min(MATE_CP, score["cp"]))
    return 100 / (1 + math.exp(-0.00368208 * cp))


def move_accuracy(drop):
    if drop <= 0:
        return 100.0
    return max(0.0, min(100.0, 103.1668 * math.exp(-0.04354 * drop) - 3.1669))


def classify(drop, is_best):
    if is_best or drop <= 0.5:
        return "best"
    if drop >= BLUNDER:
        return "blunder"
    if drop >= MISTAKE:
        return "mistake"
    if drop >= INACCURACY:
        return "inaccuracy"
    return "excellent" if drop < 2 else "good"


def _is_sacrifice(board, move):
    """True when the moved piece can be taken for a clear material loss."""
    moved = board.piece_type_at(move.from_square)
    if moved in (chess.PAWN, chess.KING):
        return False
    gained = VALUES.get(board.piece_type_at(move.to_square), 0)
    after = board.copy(stack=False)
    after.push(move)
    for reply in after.legal_moves:
        if reply.to_square == move.to_square:
            attacker = VALUES[after.piece_type_at(reply.from_square)]
            recapture = after.is_attacked_by(board.turn, move.to_square)
            loss = VALUES[moved] - gained - (attacker if recapture else 0)
            if loss >= 2:
                return True
    return False


def refine(label, board, move, before, after, second, previous):
    """Upgrade or rename a label. Chances are the mover's, from 0 to 100."""
    if label in ("best", "excellent"):
        if after >= 50 and before <= 92 and _is_sacrifice(board, move):
            return "brilliant"
        recapture = (board.move_stack and board.is_capture(move)
                     and board.peek().to_square == move.to_square)
        if (label == "best" and second is not None and before - second >= 12
                and 15 <= before and not recapture and board.legal_moves.count() > 1):
            return "great"
    elif (label in ("mistake", "blunder") and previous in ("mistake", "blunder")
          and after >= 35):
        return "miss"  # the opponent slipped and the chance went unused
    return label


def game_accuracy(values):
    """Mean of the plain and harmonic means, so one blunder is not averaged away."""
    if not values:
        return None
    harmonic = statistics.harmonic_mean([max(v, 1.0) for v in values])
    return round((statistics.fmean(values) + harmonic) / 2, 1)


def _score(pov):
    white = pov.white()
    if white.is_mate():
        return {"mate": white.mate(), "white_wins": white > chess.engine.Cp(0)}
    return {"cp": white.score()}


def evaluate(engine, board, limit, lines=2):
    """The score, the best line, and the second-best score when there is one."""
    if board.is_checkmate():
        return {"mate": 0, "white_wins": board.turn == chess.BLACK}, [], None
    if board.is_stalemate() or board.is_insufficient_material():
        return {"cp": 0}, [], None
    infos = engine.analyse(board, limit, multipv=lines)
    second = _score(infos[1]["score"]) if len(infos) > 1 else None
    return _score(infos[0]["score"]), list(infos[0].get("pv", [])), second


def san_line(board, moves, length=6):
    board = board.copy(stack=False)
    sans = []
    for move in moves[:length]:
        if move not in board.legal_moves:
            break
        sans.append(board.san(move))
        board.push(move)
    return sans


def analyse_game(engine, pgn, depth, progress=None, stop=None):
    """Review a whole game. Returns None when stopped before the end."""
    game = chess.pgn.read_game(io.StringIO(pgn))
    if game is None:
        raise ValueError(_("This game has no readable moves."))
    board = game.board()
    limit = chess.engine.Limit(depth=depth)
    played = list(game.mainline_moves())
    score, line, second = evaluate(engine, board, limit)
    start = score
    moves = []
    accuracies = {chess.WHITE: [], chess.BLACK: []}
    counts = {c: dict.fromkeys(LABELS, 0) for c in ("white", "black")}
    previous = None
    for index, move in enumerate(played):
        if stop is not None and stop.is_set():
            return None
        mover = board.turn
        sign = 1 if mover == chess.WHITE else -1

        def chances(value):
            return 50 + sign * (win_percent(value) - 50)

        before = chances(score)
        runner_up = None if second is None else chances(second)
        san = board.san(move)
        best = line[0] if line else None
        best_san = board.san(best) if best else None
        best_line = san_line(board, line)
        previous_board = board.copy()
        is_best = move == best
        board.push(move)
        score, line, second = evaluate(engine, board, limit)
        after = chances(score)
        drop = 0.0 if is_best else max(0.0, before - after)
        label = refine(classify(drop, is_best), previous_board, move, before, after,
                       runner_up, previous)
        previous = label
        color = "white" if mover == chess.WHITE else "black"
        counts[color][label] += 1
        accuracies[mover].append(move_accuracy(drop))
        moves.append({"uci": move.uci(), "san": san, "score": score,
                      "best": best.uci() if best else None, "best_san": best_san,
                      "line": best_line, "label": label, "drop": round(drop, 1)})
        if progress:
            progress(index + 1, len(played))
    return {"version": VERSION, "depth": depth, "start": start, "moves": moves,
            "counts": counts,
            "accuracy": {"white": game_accuracy(accuracies[chess.WHITE]),
                         "black": game_accuracy(accuracies[chess.BLACK])}}


class LiveEngine:
    """Evaluate whatever position was asked for last, on one background thread."""

    def __init__(self, path, depth, on_result, on_error):
        self._path, self._depth = path, depth
        self._on_result, self._on_error = on_result, on_error
        self._wanted = None
        self._wake = threading.Event()
        self._closed = False
        threading.Thread(target=self._work, daemon=True).start()

    def request(self, board):
        self._wanted = board.copy()
        self._wake.set()

    def close(self):
        self._closed = True
        self._wake.set()

    def _work(self):
        engine = None
        try:
            engine = open_engine(self._path)
            while True:
                self._wake.wait()
                self._wake.clear()
                if self._closed:
                    return
                board = self._wanted
                score, line, _second = evaluate(
                    engine, board, chess.engine.Limit(depth=self._depth), lines=1)
                if not self._wake.is_set():  # nothing newer was asked meanwhile
                    self._on_result(board, score, line)
        except (OSError, chess.engine.EngineError) as error:
            self._on_error(str(error))
        finally:
            if engine:
                engine.close()


class BatchAnalyzer:
    """Analyse many games on background threads, one engine per thread.

    pause() holds every worker, which the app does during live games: engine
    help while playing is cheating.
    """

    def __init__(self, store, engine_path, depth, workers=1,
                 on_progress=lambda done, total: None,
                 on_finished=lambda error: None,
                 on_game=lambda game_id: None):
        self._store = store
        self._engine_path = engine_path
        self._depth = depth
        self._workers = workers
        self._on_progress = on_progress
        self._on_finished = on_finished
        self._on_game = on_game  # a game started or finished
        self._stop = threading.Event()
        self._running = threading.Event()
        self._running.set()
        self._lock = threading.Lock()
        self._queue, self._working = [], {}  # working: id -> percent
        self._done, self._total, self._alive = 0, 0, 0
        self._error = None
        self.older = False  # working slowly through the backlog
        self.failed = set()  # games that could not be read

    @property
    def active(self):
        return self._alive > 0

    @property
    def stopped(self):
        return self._stop.is_set()

    @property
    def paused(self):
        return not self._running.is_set()

    def state(self, game_id):
        """A percentage while being analysed, "queued", or None."""
        with self._lock:
            if game_id in self._working:
                return self._working[game_id]
            return "queued" if game_id in self._queue else None

    def add(self, ids, first=False):
        """Queue more games. Already queued ones are left where they are,
        unless `first` moves them all to the front."""
        with self._lock:
            known = {*self._queue, *self._working}
            new = [i for i in ids if i not in known]
            self._total += len(new)
            if first:
                front = [i for i in ids if i not in self._working]
                self._queue = front + [i for i in self._queue if i not in front]
            else:
                self._queue += new

    def known(self):
        """The games queued or being analysed."""
        with self._lock:
            return {*self._queue, *self._working}

    def prioritize(self, game_id):
        with self._lock:
            if game_id in self._queue:
                self._queue.remove(game_id)
                self._queue.insert(0, game_id)

    def start(self, ids):
        self._queue = list(ids)
        self._total = len(self._queue)
        self._alive = max(1, min(self._workers, self._total))
        for _ in range(self._alive):
            threading.Thread(target=self._work, daemon=True).start()

    def stop(self):
        self._stop.set()
        self._running.set()

    def pause(self):
        self._running.clear()

    def resume(self):
        self._running.set()

    def _work(self):
        engine = None
        try:
            engine = open_engine(self._engine_path)
            _be_polite(engine)
            while not self._stop.is_set():
                self._running.wait()
                with self._lock:
                    if not self._queue:
                        break
                    game_id = self._queue.pop(0)
                    self._working[game_id] = 0
                self._on_game(game_id)

                def progress(done, total):
                    self._running.wait()
                    percent = 100 * done // total
                    if percent // 10 != self._working[game_id] // 10:
                        self._working[game_id] = percent
                        self._on_game(game_id)

                try:
                    result = analyse_game(engine, self._store.get(game_id)["pgn"],
                                          self._depth, progress, self._stop)
                except (ValueError, AssertionError):
                    result = None  # unreadable game: skip it, keep the queue going
                    self.failed.add(game_id)
                if result:
                    self._store.save_analysis(game_id, result)
                with self._lock:
                    del self._working[game_id]
                    self._done += 1
                    done, total = self._done, self._total
                self._on_game(game_id)
                self._on_progress(done, total)
        except (OSError, chess.engine.EngineError) as error:
            self._error = str(error)
        finally:
            if engine:
                engine.close()
            with self._lock:
                self._alive -= 1
                last = self._alive == 0
            if last:
                self._on_finished(self._error)


def _be_polite(engine):
    """Background analysis should not slow down the rest of the computer."""
    try:
        os.setpriority(os.PRIO_PROCESS, engine.transport.get_pid(), 10)
    except (AttributeError, OSError):
        pass
