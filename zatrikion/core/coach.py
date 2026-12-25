"""Optional advice from the person's own Claude Code or Codex.

Neither tool searches for moves. They only reword facts that Stockfish and the
rules in insights.py already found. The app launches the installed, unmodified
command and never reads or stores its sign-in. The facts do leave the computer,
so the interface asks first.
"""

import os
import shutil
import subprocess
import tempfile

import chess

from ..i18n import _

TOOLS = {"claude": "Claude Code", "codex": "Codex"}
COMPANIES = {"claude": "Anthropic", "codex": "OpenAI"}
TIMEOUT = 180

KIND_FACTS = {
    "allowed_mate": "let the opponent force checkmate",
    "missed_mate": "missed a forced checkmate",
    "hung_piece": "left a piece where it could be won",
    "missed_material": "missed a chance to win a piece",
    "other": "made a positional or calculation error",
}

_SYSTEM = ("You are a friendly chess coach for a club player. Use only the facts "
           "given. Never name a move, square or line that is not in the facts. "
           "Write short plain sentences without Markdown. Do not run commands or "
           "read files.")


def find_tool(name):
    local = os.path.expanduser(f"~/.local/bin/{name}")  # missing from desktop PATHs
    return shutil.which(name) or (local if os.access(local, os.X_OK) else None)


def available():
    return [name for name in TOOLS if find_tool(name)]


def summary_prompt(stats):
    errors = [(k, c) for k, c in sorted(stats["kinds"].items(), key=lambda i: -i[1])
              if c and k != "other"][:2]
    lines = [f"Analyzed games: {stats['games']}. Average accuracy: {stats['accuracy']}%."]
    lines += [f"Frequent error {i}: the player {KIND_FACTS[k]}, {c} times."
              for i, (k, c) in enumerate(errors, 1)]
    worst = max(stats["phases"], key=lambda p: stats["phases"][p]["rate"])
    lines.append(f"Errors happen most often in the {worst}.")
    if stats["openings"]:
        opening = stats["openings"][0]
        lines.append(f"Weakest opening: {opening['name']}, {opening['accuracy']}% "
                     f"accuracy over {opening['games']} games.")
    return ("Facts:\n" + "\n".join(lines) + "\n\nFor each frequent error, give one "
            "concrete habit to practise at the board. Then one sentence on the phase "
            "and opening. At most 120 words.")


def mistake_prompt(mistake):
    board = chess.Board(mistake["fen"])
    facts = [f"The player had {'White' if mistake['color'] else 'Black'}, "
             f"in the {mistake['phase']}.",
             f"The player moved {_describe(board, mistake['uci'])}. It was a "
             f"{mistake['label']}: the player {KIND_FACTS[mistake['kind']]}."]
    if mistake["best"]:
        facts.append(f"The engine preferred moving {_describe(board, mistake['best'])}.")
    if mistake["reply"]:
        board.push_uci(mistake["uci"])
        facts.append(f"The opponent's best answer was to move "
                     f"{_describe(board, mistake['reply'])}.")
    return ("Facts:\n" + "\n".join(facts) + "\n\nIn at most 60 words, say what to "
            "check before making a move like this next time.")


def _describe(board, uci):
    move = chess.Move.from_uci(uci)
    piece = chess.piece_name(board.piece_type_at(move.from_square))
    text = (f"the {piece} from {chess.square_name(move.from_square)} "
            f"to {chess.square_name(move.to_square)}")
    if board.is_capture(move):
        victim = board.piece_type_at(move.to_square) or chess.PAWN
        text += f", capturing a {chess.piece_name(victim)}"
    return text


def command(tool, path, system, out_file):
    """Both run with tools off or read-only, and keep no session."""
    if tool == "claude":
        return [path, "-p", "--safe-mode", "--tools", "", "--strict-mcp-config",
                "--no-session-persistence", "--output-format", "text",
                "--system-prompt", system]
    return [path, "exec", "--sandbox", "read-only", "--skip-git-repo-check",
            "--ephemeral", "--ignore-user-config", "--ignore-rules",
            "--output-last-message", out_file, "-"]


class Request:
    """One question. run() blocks; cancel() may be called from another thread."""

    def __init__(self, tool, prompt, language="English"):
        self.tool = tool
        self.prompt = prompt
        self.system = f"{_SYSTEM} Answer in {language}."
        self.cancelled = False
        self._process = None

    def run(self):
        path = find_tool(self.tool)
        if not path:
            raise RuntimeError(_("{name} is not installed.").format(name=TOOLS[self.tool]))
        with tempfile.TemporaryDirectory() as folder:  # nothing of the person's nearby
            out_file = os.path.join(folder, "answer.txt")
            text = self.prompt if self.tool == "claude" else (
                f"{self.system}\n\n{self.prompt}")
            self._process = subprocess.Popen(
                command(self.tool, path, self.system, out_file), cwd=folder,
                stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                stderr=subprocess.PIPE, text=True)
            if self.cancelled:
                self._process.kill()
            try:
                output, errors = self._process.communicate(text, timeout=TIMEOUT)
            except subprocess.TimeoutExpired:
                self._process.kill()
                self._process.communicate()
                raise RuntimeError(_("{name} took too long.").format(name=TOOLS[self.tool])) from None
            if self.cancelled:
                return ""
            if self._process.returncode:
                detail = (errors.strip() or output.strip())[-300:]
                raise RuntimeError(_("{name} failed.").format(name=TOOLS[self.tool]) + f" {detail}")
            if self.tool == "codex":
                with open(out_file, encoding="utf-8") as file:
                    output = file.read()
            return output.strip()

    def cancel(self):
        self.cancelled = True
        if self._process and self._process.poll() is None:
            self._process.kill()
