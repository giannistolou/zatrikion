"""Puzzle rules: replay the source game, then check the solver's moves."""

import io

import chess
import chess.pgn


class Puzzle:
    def __init__(self, data):
        info = data["puzzle"]
        game = chess.pgn.read_game(io.StringIO(data["game"]["pgn"]))
        self.board = game.board()
        self.last_move = None
        for move in list(game.mainline_moves())[: info["initialPly"] + 1]:
            self.board.push(move)
            self.last_move = move
        self.id = info["id"]
        self.rating = info["rating"]
        self.themes = info.get("themes", [])
        self.color = self.board.turn
        self.solution = [chess.Move.from_uci(m) for m in info["solution"]]
        self.index = 0

    @property
    def solved(self):
        return self.index >= len(self.solution)

    def expected(self):
        return None if self.solved else self.solution[self.index]

    def try_move(self, move):
        """Play the solver's move if it is right. Any checkmate also counts."""
        if self.solved or move not in self.board.legal_moves:
            return False
        self.board.push(move)
        if move == self.solution[self.index]:
            self.index += 1
        elif self.board.is_checkmate():
            self.index = len(self.solution)
        else:
            self.board.pop()
            return False
        self.last_move = move
        return True

    def reply(self):
        """Play the opponent's answer, if there is one."""
        move = self.expected()
        if move is None:
            return None
        self.board.push(move)
        self.last_move = move
        self.index += 1
        return move
