import json
import os
import tempfile
import threading
import unittest

import chess

from zatrikion.core import pgn, variants
from zatrikion.core.clock import Clock
from zatrikion.core.sound import sound_for
from zatrikion.core import analysis, coach, importer, insights, stats
from zatrikion.core.puzzle import Puzzle
from zatrikion.core import explain, localplay, material, ratings
from zatrikion.core.store import Store

SCHOLARS = "1. e4 e5 2. Bc4 Nc6 3. Qh5 Nf6 4. Qxf7# 1-0"


def chesscom_game(white="win", black="checkmated"):
    return {"rules": "chess", "pgn": SCHOLARS, "uuid": "u1", "url": "x",
            "end_time": 1000, "time_class": "rapid",
            "white": {"username": "Me", "result": white, "rating": 1500},
            "black": {"username": "Them", "result": black, "rating": 1490}}


class ImportTest(unittest.TestCase):
    def test_results(self):
        self.assertEqual(importer.chesscom_record(chesscom_game(), "Me")["result"], "1-0")
        draw = chesscom_game("agreed", "agreed")
        self.assertEqual(importer.chesscom_record(draw, "Me")["result"], "1/2-1/2")

    def test_variants_skipped(self):
        game = chesscom_game() | {"rules": "chess960"}
        self.assertIsNone(importer.chesscom_record(game, "me"))
        self.assertIsNone(importer.lichess_record({"variant": "atomic"}, "me"))

    def test_lichess_ai(self):
        record = importer.lichess_record({
            "id": "abc", "variant": "standard", "pgn": SCHOLARS, "status": "mate",
            "createdAt": 5, "winner": "white", "players": {
                "white": {"user": {"name": "Me"}, "rating": 1500},
                "black": {"aiLevel": 3}}}, "Me")
        self.assertEqual(record["black"], "Stockfish level 3")

    def test_store_ignores_duplicates(self):
        with tempfile.TemporaryDirectory() as folder:
            store = Store(os.path.join(folder, "g.db"))
            record = importer.chesscom_record(chesscom_game(), "Me")
            self.assertEqual(store.add([record]), 1)
            self.assertEqual(store.add([record]), 0)
            self.assertEqual(store.count("chess.com", "ME"), 1)


class StatsTest(unittest.TestCase):
    def game(self, result, played, speed="rapid"):
        return {"white": "Me", "black": "X", "username": "me", "result": result,
                "white_rating": 1500, "black_rating": 1600, "speed": speed,
                "source": "lichess", "played": played, "opening": "Italian Game",
                "pgn": '[Termination "Time forfeit"]\n\n1. e4 *', "analysis": None}

    def test_results_and_filters(self):
        day = stats.DAY_MS
        games = [self.game("1-0", 100 * day), self.game("0-1", 99 * day),
                 self.game("1/2-1/2", day, "blitz")]
        data = stats.compute(games)
        self.assertEqual(data["total"], {"win": 1, "draw": 1, "loss": 1})
        self.assertEqual(data["score"], 50)
        self.assertEqual((data["won_on_time"], data["lost_on_time"]), (1, 1))
        self.assertEqual(data["opponents"]["stronger"]["win"], 1)
        recent = stats.select(games, days=30, now_ms=101 * day)
        self.assertEqual(len(recent), 2)
        self.assertEqual(len(stats.select(games, speed="blitz")), 1)


class ProgressTest(unittest.TestCase):
    def test_verdict(self):
        rising = {("lichess", "rapid"): [(i, 1000 + 3 * i) for i in range(40)]}
        self.assertEqual(stats.progress(rising, [], [])["verdict"], "better")
        falling = [90.0] * 10 + [70.0] * 10
        self.assertEqual(stats.progress({}, falling, [])["verdict"], "worse")
        self.assertEqual(stats.progress({}, [], [])["verdict"], "unknown")

    def test_first_moves(self):
        pgn = '[Event "x"]\n\n1. d4 {[%clk 0:09:58]} 1... Nf6 {[%clk 0:09:57]} 2. c4 *'
        self.assertEqual(stats.first_moves(pgn), ["d4", "Nf6"])


class SavedStatsTest(unittest.TestCase):
    def test_batches_give_the_same_stats(self):
        with tempfile.TemporaryDirectory() as folder:
            store = Store(os.path.join(folder, "g.db"))
            for i in range(3):
                record = importer.chesscom_record(chesscom_game(), "Me")
                store.add([record | {"id": str(i), "played": i}])
            self.assertEqual(store.undigested_count(), 3)
            self.assertEqual(store.digest_batch(2), 2)
            self.assertEqual([g["id"] for g in store.summaries()], ["1", "2"])
            self.assertEqual((store.digest_batch(2), store.digest_batch(2)), (1, 0))
            self.assertEqual(stats.compute(store.summaries())["first_moves"], [("e4", 3)])

    def test_rating_change(self):
        day = ratings.DAY_MS
        games = [(0, 1500, 1.0, 1600), (95 * day, 1520, 1.0, 1400),
                 (99 * day, 1510, 0.0, 1500)]
        week = ratings.change(games, 7, 100 * day)
        self.assertEqual((week["change"], week["games"], week["score"]), (10, 2, 50))
        self.assertEqual(ratings.change(games, 7, 200 * day)["games"], 0)
        entry = [{"games": games}]
        self.assertEqual(ratings.active(entry, 199 * day), entry)
        self.assertEqual(ratings.active(entry, 200 * day), [])
        entry = [{"source": "lichess", "speed": "blitz", "games": games}]
        after = ratings.after_each_game(entry, {"blitz": 1530})[0]["games"]
        self.assertEqual([g[1] for g in after], [1520, 1510, 1530])
        found = ratings.milestones(games)
        self.assertEqual((found["streak"], found["best_win"][3], found["to_goal"]),
                         (2, 1600, 90))


class QueueTest(unittest.TestCase):
    def test_recent_pending_and_queue(self):
        with tempfile.TemporaryDirectory() as folder:
            store = Store(os.path.join(folder, "g.db"))
            for i in range(3):
                record = importer.chesscom_record(chesscom_game(), "Me")
                store.add([record | {"id": str(i), "played": i}])
            self.assertEqual(store.recent_pending(2), ["2", "1"])
            self.assertEqual(store.counts(), (0, 3))
        front = analysis.BatchAnalyzer(None, "", 8)
        front.add(["old1", "old2"])
        front.add(["new", "old2"], first=True)
        self.assertEqual(front._queue, ["new", "old2", "old1"])
        batch = analysis.BatchAnalyzer(None, "", 8)
        batch.add(["a", "b"])
        batch.prioritize("b")
        self.assertEqual((batch.state("b"), batch.state("zz")), ("queued", None))


class CoachTest(unittest.TestCase):
    def test_tools_are_off(self):
        claude = coach.command("claude", "claude", "s", "o")
        self.assertEqual(claude[claude.index("--tools") + 1], "")
        codex = coach.command("codex", "codex", "s", "o")
        self.assertEqual(codex[codex.index("--sandbox") + 1], "read-only")


class PuzzleTest(unittest.TestCase):
    def test_wrong_then_right(self):
        puzzle = Puzzle({"game": {"pgn": "e4 e5 Bc4 Nc6 Qh5 Nf6"}, "puzzle": {
            "id": "p", "rating": 800, "initialPly": 5, "solution": ["h5f7"]}})
        self.assertFalse(puzzle.try_move(chess.Move.from_uci("h5e5")))
        self.assertTrue(puzzle.try_move(chess.Move.from_uci("h5f7")))
        self.assertTrue(puzzle.solved)


class AnalysisTest(unittest.TestCase):
    def test_labels(self):
        self.assertEqual(analysis.classify(20, False), "blunder")
        self.assertEqual(analysis.classify(12, False), "mistake")
        self.assertEqual(analysis.classify(20, True), "best")
        self.assertEqual(analysis.move_accuracy(0), 100)

    @unittest.skipUnless(analysis.find_engine(), "Stockfish is not installed")
    def test_review_and_insights(self):
        engine = analysis.open_engine(analysis.find_engine())
        try:
            result = analysis.analyse_game(engine, SCHOLARS, 10)
        finally:
            engine.close()
        json.dumps(result)
        stats = insights.compute([{
            "id": "g", "white": "Them", "black": "Me", "username": "me",
            "pgn": SCHOLARS, "analysis": result, "opening": "Italian Game", "played": 1}])
        self.assertEqual(stats["games"], 1)
        # 3... Nf6 allows Qxf7 mate.
        self.assertEqual(stats["kinds"]["allowed_mate"], 1)
        mistake = stats["mistakes"][0]
        self.assertEqual(mistake["played"], "Nf6")
        self.assertIn("knight from g8 to f6", coach.mistake_prompt(mistake))
        self.assertIn("checkmate", coach.summary_prompt(stats))

    def test_hung_piece(self):
        board = chess.Board("4k3/8/8/3p4/8/8/8/2N1K3 w - - 0 1")
        move = chess.Move.from_uci("c1b3")  # safe square
        info = {"score": {"cp": 0}, "best": None}
        self.assertEqual(insights.kind_of(board, move, {"cp": 0}, info, None), "other")
        board = chess.Board("4k3/8/8/3p4/8/8/3N4/4K3 w - - 0 1")
        move = chess.Move.from_uci("d2c4")  # the d5 pawn takes it
        self.assertEqual(insights.kind_of(board, move, {"cp": 0}, info, "d5c4"),
                         "hung_piece")


class NewRulesTest(unittest.TestCase):
    def test_captured_pieces(self):
        board = chess.Board()
        for san in "e4 d5 exd5 Qxd5".split():
            board.push_san(san)
        by_white, by_black, lead = material.captured(board)
        self.assertEqual((by_white, by_black, lead), ([chess.PAWN], [chess.PAWN], 0))

    def test_move_types(self):
        board = chess.Board()
        move = chess.Move.from_uci("e2e4")
        self.assertEqual(analysis.refine("best", board, move, 55, 55, 30, None), "great")
        self.assertEqual(analysis.refine("best", board, move, 55, 55, 54, None), "best")
        self.assertEqual(analysis.refine("blunder", board, move, 80, 50, 0, "blunder"),
                         "miss")

    def test_explains_a_hanging_piece(self):
        board = chess.Board("4k3/8/8/3p4/8/8/3N4/4K3 w - - 0 1")
        info = {"label": "blunder", "score": {"cp": -300}, "best": None}
        text = explain.explain(board, chess.Move.from_uci("d2c4"), info, {"cp": 0}, "d5c4")
        self.assertIn("knight on c4", text)

    @unittest.skipUnless(analysis.find_engine(), "Stockfish is not installed")
    def test_local_opponent_moves(self):
        engine = analysis.open_engine(analysis.find_engine())
        try:
            for level in (1, 8):
                self.assertIn(localplay.reply(engine, chess.Board(), level),
                              chess.Board().legal_moves)
        finally:
            engine.close()


class BatchTest(unittest.TestCase):
    @unittest.skipUnless(analysis.find_engine(), "Stockfish is not installed")
    def test_batch_saves_results(self):
        with tempfile.TemporaryDirectory() as folder:
            store = Store(os.path.join(folder, "g.db"))
            store.add([importer.chesscom_record(chesscom_game(), "Me")])
            finished = threading.Event()
            errors = []
            batch = analysis.BatchAnalyzer(
                store, analysis.find_engine(), 8, 2,
                on_finished=lambda e: (errors.append(e), finished.set()))
            batch.start(store.pending())
            self.assertTrue(finished.wait(60))
            self.assertEqual(errors, [None])
            self.assertEqual(store.pending(), [])


class VariantClockPgnTest(unittest.TestCase):
    def test_move_sounds(self):
        board = chess.Board()
        heard = []
        for san in ("e4", "d5", "exd5", "Qxd5", "Nc3", "Qe5+"):
            before, move = board.copy(), board.parse_san(san)
            board.push(move)
            heard.append(sound_for(before, board, move))
        self.assertEqual(heard, ["move", "move", "capture", "capture", "move", "check"])
        # Stepping back and jumping ahead are silent.
        self.assertIsNone(sound_for(board, chess.Board(), board.peek()))
        self.assertIsNone(sound_for(chess.Board(), board, board.peek()))
        drop = variants.new_board("crazyhouse")
        for uci in ("e2e4", "d7d5", "e4d5", "d8d5"):
            drop.push_uci(uci)
        before, move = drop.copy(), chess.Move.from_uci("P@e4")
        drop.push(move)
        self.assertEqual(sound_for(before, drop, move), "move")

    def test_variant_boards_read_lichess_moves(self):
        board = variants.new_board("crazyhouse")
        for uci in "e2e4 d7d5 e4d5 d8d5 P@e4".split():
            board.push(board.parse_uci(uci))
        self.assertEqual(board.piece_at(chess.E4), chess.Piece(chess.PAWN, chess.WHITE))
        # Chess960 castling arrives as the king taking its own rook.
        fen = "r3k2r/8/8/8/8/8/8/R3K2R w KQkq - 0 1"
        board = variants.new_board("chess960", fen)
        board.push(board.parse_uci("e1h1"))
        self.assertEqual(board.king(chess.WHITE), chess.G1)
        for key in variants.NAMES:
            self.assertTrue(any(variants.start_board(key).legal_moves), key)

    def test_clock_increment_pause_and_flag(self):
        now = [0.0]
        clock = Clock(1, 2, now=lambda: now[0])
        clock.start(chess.WHITE)
        now[0] = 10
        clock.press()
        self.assertEqual(clock.remaining(chess.WHITE), 52_000)
        self.assertEqual(clock.running, chess.BLACK)
        clock.pause()
        now[0] = 500
        self.assertEqual(clock.remaining(chess.BLACK), 60_000)
        clock.press()
        self.assertEqual(clock.running, chess.BLACK)
        clock.resume()
        now[0] = 561
        self.assertEqual(clock.flagged(), chess.BLACK)

    def test_pgn_record(self):
        record = pgn.record('[White "Ann"]\n[WhiteElo "1500"]\n\n1. e4 e5 *')
        self.assertEqual((record["white"], record["white_rating"], record["source"]),
                         ("Ann", 1500, "pgn"))
        for bad in ("", "hello", "1. e4 e4 *", '[Variant "Atomic"]\n\n1. e4 *'):
            with self.assertRaises(ValueError):
                pgn.record(bad)


if __name__ == "__main__":
    unittest.main()
