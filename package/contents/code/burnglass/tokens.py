"""Token reader (feature 2): Claude Code's session logs to replies. docs/data.md has the rules.

Log lines hold private text. Nothing here may keep, print or return any of it: only model names,
token counts, days and hashes leave this module.
"""

from __future__ import annotations

import hashlib
import json
import os
import stat
import time
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, BinaryIO

from .contract import BurnglassError, Problem, Reply, ScanResult, Tokens
from .days import FIRST_DAY, local_day, plausible

# Raise this when the rules for counting change: every log is then read again.
MARKS_VERSION = 1
WROTE, ADVISED = "wrote", "advised"  # what a model did for a reply
SYNTHETIC = "<synthetic>"  # Claude Code's own messages, which no model wrote
BUFFER = 1 << 20
# Longer lines are skipped without holding them in memory. They are pasted files and tool
# results; a reply cannot get near this size, because its output tokens are limited.
LONGEST_LINE = 32 << 20
GUARD = 1024  # bytes before the mark that must be unchanged to go on from there
MOST_TOKENS = 10**12  # a higher count for one reply is not a count
NEVER = "never"  # sorts after every day

UNREADABLE = "Some of Claude Code's logs could not be read, so the token count may be too low."
BAD_DATE = "Some replies have an impossible date and are not counted."


def scan(claude_dir: Path, marks: dict) -> ScanResult:
    """Reads what was added since `marks`. {} means: read everything."""
    old = _files_in(marks)
    paths, complete = _find_logs(claude_dir / "projects")
    found = _Found(today=local_day(time.time()))
    new: dict[str, list] = {}
    for path in paths:
        name = _hash(os.fspath(path))
        before = _Mark.load(old.get(name))
        try:
            new[name] = _read(path, before, found).save()
        except FileNotFoundError:
            pass  # deleted since we listed it
        except OSError:
            complete = False
    if not complete:
        # What cannot be read today may be back tomorrow. Its old mark still holds then.
        new = old | new

    problems = []
    if not complete:
        problems.append(Problem("tokens", "log_unreadable", UNREADABLE))
    if any(mark[-1] for mark in new.values()):
        problems.append(Problem("tokens", "bad_date", BAD_DATE))
    return ScanResult(found.replies(), {"version": MARKS_VERSION, "files": new}, tuple(problems))


def _hash(*parts: str) -> str:
    # A broken log can hold half of a surrogate pair, which plain UTF-8 refuses. File names that
    # are not UTF-8 arrive in the same form.
    text = "\0".join(parts).encode("utf-8", "surrogatepass")
    return hashlib.sha256(text).hexdigest()[:24]


# Files


@dataclass(frozen=True)
class _Mark:
    """How far one file was read. The tail is a hash, so it holds no text."""

    offset: int = 0  # the end of the last complete line that was read
    size: int = -1  # the size and time of the file at that moment
    changed: int = -1
    tail: str = ""  # hash of the last bytes before the offset
    # "" when every reply that was read counts. Otherwise some have an impossible date, and this
    # is the first day of those that lie in the future, or NEVER. When that day comes near, it was
    # our own clock that was behind, so the file is read again.
    left_out: str = ""

    def save(self) -> list:
        return [self.offset, self.size, self.changed, self.tail, self.left_out]

    @staticmethod
    def load(saved: Any) -> _Mark | None:
        if not isinstance(saved, list) or [type(x) for x in saved] != [int, int, int, str, str]:
            return None
        return _Mark(*saved) if saved[0] >= 0 else None


def _files_in(marks: dict) -> dict[str, list]:
    files = marks.get("files")
    if marks.get("version") != MARKS_VERSION or not isinstance(files, dict):
        return {}
    return {name: saved for name, saved in files.items() if _Mark.load(saved)}


def _find_logs(root: Path) -> tuple[list[Path], bool]:
    """Every session log below root, and whether all folders could be listed."""
    logs, folders, seen, complete = [], [root], set(), True
    while folders:
        folder = folders.pop()
        try:
            info = os.stat(folder)
            if (info.st_dev, info.st_ino) in seen:  # links can lead in a circle
                continue
            seen.add((info.st_dev, info.st_ino))
            with os.scandir(folder) as entries:
                for entry in entries:
                    if entry.is_dir():
                        folders.append(Path(entry.path))
                    elif entry.name.endswith(".jsonl"):
                        logs.append(Path(entry.path))
        except FileNotFoundError:
            pass  # no session was ever saved, or the folder was deleted just now
        except OSError:
            if folder == root:
                raise BurnglassError("tokens", "log_unreadable",
                                     "Claude Code's logs could not be read.") from None
            complete = False
    return sorted(logs), complete


def _read(path: Path, before: _Mark | None, found: _Found) -> _Mark:
    """Adds the new replies of one file to `found`, and says how far it was read."""
    info = os.stat(path)
    if not stat.S_ISREG(info.st_mode):
        return _Mark()  # opening a pipe could wait forever
    if before and plausible(before.left_out, found.today):
        before = None
    if before and (before.size, before.changed) == (info.st_size, info.st_mtime_ns):
        return before

    with open(path, "rb", buffering=BUFFER) as file:
        # What is written from here on is for the next scan, which sees that the size changed.
        info = os.fstat(file.fileno())
        offset, left_out = 0, ""
        if before and _tail(file, before.offset) == before.tail:
            offset, left_out = before.offset, before.left_out
        file.seek(offset)
        for line, end in _lines(file, offset, info.st_size):
            if b'"usage"' in line and b'"assistant"' in line:  # spares parsing all other lines
                left_out = min(filter(None, (left_out, found.add(line))), default="")
            offset = end
        return _Mark(offset, info.st_size, info.st_mtime_ns, _tail(file, offset), left_out)


def _tail(file: BinaryIO, offset: int) -> str:
    start = max(0, offset - GUARD)
    file.seek(start)
    return hashlib.sha256(file.read(offset - start)).hexdigest()[:24]


def _lines(file: BinaryIO, start: int, stop: int) -> Iterator[tuple[bytes, int]]:
    """Each line, with the offset to go on from after it.

    A last line without a line break may still grow, so its offset is its own start. It is
    returned all the same: if it is complete JSON, nothing is missing.
    """
    at = start
    while at < stop:
        line = file.readline(min(LONGEST_LINE, stop - at))
        end = at + len(line)
        if line.endswith(b"\n"):
            yield line, end
        elif end >= stop or not line:
            yield line, at
            return
        else:
            while not line.endswith(b"\n"):
                line = file.readline(min(BUFFER, stop - end))
                if not line:
                    return
                end += len(line)
            yield b"", end
        at = end


# Replies


class _Found:
    """The replies of one scan, each joined from all its lines in all files."""

    def __init__(self, today: str):
        self.today = today
        self._replies: dict[str, tuple[float, str, Tokens]] = {}

    def add(self, line: bytes) -> str:
        """Reads one line. When its date is impossible, returns the day or NEVER, otherwise ""."""
        try:
            entry = json.loads(line)
        except (ValueError, RecursionError):
            return ""
        parts = _parts(entry)
        if not parts:
            return ""
        try:
            at = _time(entry.get("timestamp"))
            day = local_day(at)
        except (TypeError, ValueError, OverflowError, OSError):
            return NEVER
        if not plausible(day, self.today):
            return NEVER if day < FIRST_DAY else day
        for key, model, tokens in parts:
            first, _, highest = self._replies.get(key, (at, model, tokens))
            self._replies[key] = (min(first, at), model, highest.highest(tokens))
        return ""

    def replies(self) -> tuple[Reply, ...]:
        return tuple(Reply(key, local_day(at), model, tokens)
                     for key, (at, model, tokens) in self._replies.items())


def _time(value: Any) -> float:
    """The Unix time of a line. Raises when there is none."""
    at = datetime.fromisoformat(value)
    return (at if at.tzinfo else at.replace(tzinfo=timezone.utc)).timestamp()


def _parts(entry: Any) -> list[tuple[str, str, Tokens]]:
    """What one line says was used, as (key, model, tokens): nearly always one part.

    `usage` covers the model that wrote the reply. Work by other models for the same reply is only
    in `usage.iterations`, and becomes a part of its own under that model. The key has the model in
    it: while a reply is written, one model can hand it over to another.
    """
    if not isinstance(entry, dict) or entry.get("type") != "assistant":
        return []
    message = entry.get("message")
    usage = message.get("usage") if isinstance(message, dict) else None
    if not isinstance(usage, dict):
        return []
    model = message.get("model")
    if not _is_model(model):
        return []

    steps = usage.get("iterations")
    steps = [x for x in steps if isinstance(x, dict)] if isinstance(steps, list) else []
    fell_back = [x for x in steps if x.get("type") == "fallback_message"]
    if fell_back and _is_model(fell_back[-1].get("model")):
        model = fell_back[-1]["model"]
    main, others = _count(usage), {}
    for step in steps:
        kind, by, tokens = step.get("type"), step.get("model"), _count(step)
        if kind == "compaction":
            main += tokens  # `usage` leaves it out
        elif kind == "advisor_message" and _is_model(by):
            others[ADVISED, by] = others.get((ADVISED, by), Tokens()) + tokens
        elif kind == "message" and fell_back and _is_model(by) and by != model and tokens.output:
            # A model that stopped halfway, after which another one took over. Without output
            # there is usually nothing to pay, and the line does not say which case it is.
            others[WROTE, by] = others.get((WROTE, by), Tokens()) + tokens

    identity = [x if isinstance(x, str) else "" for x in (message.get("id"), entry.get("requestId"))]
    if not any(identity):
        # Never seen. A copy of the line still gets the same key, and other lines another one.
        identity = ["line", str(entry.get("uuid") or [entry.get("timestamp"), model, main])]
    parts = {(WROTE, model): main} | others
    return [(_hash(*identity, role, by), by, tokens)
            for (role, by), tokens in parts.items() if tokens.total]


def _is_model(value: Any) -> bool:
    return isinstance(value, str) and value not in ("", SYNTHETIC) and value.isprintable()


def _count(usage: dict) -> Tokens:
    split = usage.get("cache_creation")
    split = split if isinstance(split, dict) else {}
    write_5m = _number(split.get("ephemeral_5m_input_tokens"))
    write_1h = _number(split.get("ephemeral_1h_input_tokens"))
    # Old lines have only the total and do not say which kind it was. 5 minutes is what the API
    # does unless it is asked for an hour, so what the split does not explain counts as that.
    unexplained = _number(usage.get("cache_creation_input_tokens")) - write_5m - write_1h
    return Tokens(
        input=_number(usage.get("input_tokens")),
        cache_read=_number(usage.get("cache_read_input_tokens")),
        cache_write_5m=write_5m + max(0, unexplained),
        cache_write_1h=write_1h,
        output=_number(usage.get("output_tokens")),
    )


def _number(value: Any) -> int:
    """A token count, or 0 for anything that is not one."""
    if type(value) not in (int, float) or not 0 <= value <= MOST_TOKENS:  # also refuses NaN
        return 0
    return int(value)
