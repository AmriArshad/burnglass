"""T3 Code import (feature 10): its usage cache to daily totals, read only.

docs/data.md, "How T3 Code's history is read", has the rules and the shape of the file. The file
holds the paths of Claude Code's logs, which have project names in them. Nothing here may keep,
print or return a path, a session id or a message id.
"""

from __future__ import annotations

import hashlib
import io
import json
import os
import re
import stat
import time
from collections.abc import Iterator
from pathlib import Path
from typing import Any, BinaryIO

from . import archive
from .contract import BurnglassError, DayUsage, Problem, Tokens, prompt_band
from .days import local_day, plausible

# The cache versions with everything that we count. Older ones do not say which cache writes were
# for an hour. Add a new one only after reading what changed in T3 Code's usageScanCache.ts.
VERSIONS = range(13, 24)
# Raise this when the rules for reading change: files that were imported before then count as new.
RULES = 2

CHANGES = ".changes"  # from version 20 on, T3 Code saves small updates in a second file
SYNTHETIC = "<synthetic>"  # Claude Code's own messages, which no model wrote
CHUNK = 1 << 20  # characters
LARGEST_FILE = 2 << 30
# One log: 600,000 replies at a hundred bytes each. Tiny rows take 26 times as much memory as text.
LONGEST_VALUE = 64 << 20
MOST_TOKENS = 10**12  # a higher count for one reply is not a count

_NAME = re.compile(r"usage-scan-cache(?:-v(\d{1,6}))?\.json")
_ADVISOR = re.compile(r"(.*:advisor):\d+", re.DOTALL)
_SPACE = re.compile(r"[ \t\r\n]*")
_decode = json.JSONDecoder().raw_decode

# (T3 Code's key for the reply, model) ->
# (Unix milliseconds, input, cache read, all cache writes, the one-hour part of them, output).
# The writes are split only after all copies are joined: a copy that an older T3 Code saved does not
# say which part was for an hour, and would count the same write once more as 5 minutes.
# Plain tuples, because a file can have a million replies.
_Replies = dict[tuple[Any, str], tuple]


class _Broken(Exception):
    """The file is not what T3 Code writes."""


def import_history(path: Path | None) -> dict[str, Any]:
    """Imports through archive.add_import(). None means: look in the usual place.

    Returns {"days_added": int, "first_day": day or None, "last_day": day or None}, and
    "problems" with a list of Problem when something was left out.
    """
    replies: _Replies = {}
    contents = []
    for number, file in enumerate([path] if path else _usual_files()):
        try:
            found, content = _read_with_changes(file)
        except BurnglassError:
            if number == 0:
                raise
            continue  # T3 Code also leaves old files that it could not read
        for key, reply in found.items():
            _join(replies, key, reply)
        contents.append(content)

    usage, left_out = _per_day(replies)
    if not usage and not left_out:
        raise _error("import_empty", "T3 Code has no saved Claude usage.")
    # With another clock, what was left out today may count later, so the file is then new again.
    today = local_day(time.time()) if left_out else ""
    days = sorted(row.day for row in usage)
    result: dict[str, Any] = {
        "days_added": archive.add_import("t3", f"{RULES} {contents} {today}", usage) if usage else 0,
        "first_day": days[0] if days else None,
        "last_day": days[-1] if days else None,
    }
    if left_out:
        result["problems"] = [Problem("import", "bad_date",
                                      "Some imported replies have an impossible date and are not "
                                      "counted.")]
    return result


def _error(code: str, message: str) -> BurnglassError:
    return BurnglassError("import", code, message)


# Finding the files


def _usual_files() -> list[Path]:
    """The caches in T3 Code's own folder, the newest version first. There is nearly always one."""
    home = os.environ.get("T3CODE_HOME", "").strip()
    if home == "~" or home.startswith("~/"):  # as T3 Code reads it
        home = str(Path.home()) + home[1:]
    folder = (Path(home) if home else Path.home() / ".t3") / "userdata"
    try:
        names = [match for name in os.listdir(folder) if (match := _NAME.fullmatch(name))]
    except (FileNotFoundError, NotADirectoryError):
        names = []
    except OSError:
        raise _unreadable() from None
    if not names:
        raise _not_found()
    names.sort(key=lambda match: int(match[1] or 0), reverse=True)
    return [folder / match[0] for match in names]


def _not_found() -> BurnglassError:
    return _error("import_not_found", "No saved usage from T3 Code was found.")


def _unreadable() -> BurnglassError:
    return _error("import_unreadable", "The T3 Code file could not be opened.")


def _too_large() -> BurnglassError:
    return _error("import_too_large", "The file is too large to import.")


def _read_with_changes(path: Path) -> tuple[_Replies, str]:
    """The replies of a cache and of its changes file, and a hash of both."""
    base = path.with_name(path.name.removesuffix(CHANGES))
    replies: _Replies = {}
    content = hashlib.sha256()
    missing = 0
    files = (base, base.with_name(base.name + CHANGES))
    for file in files:
        try:
            if not stat.S_ISREG(os.stat(file).st_mode):  # opening a pipe could wait forever
                raise _unreadable()
            with open(file, "rb") as data:
                if os.fstat(data.fileno()).st_size > LARGEST_FILE:
                    raise _too_large()
                content.update(hashlib.file_digest(data, "sha256").digest())
                data.seek(0)
                # What the changes replace or no longer have was used all the same, so nothing
                # of the base is taken back.
                for key, reply in _read(data).items():
                    _join(replies, key, reply)
        except FileNotFoundError:
            missing += 1
        except OSError:
            raise _unreadable() from None
        except (_Broken, UnicodeDecodeError):
            raise _error("import_damaged", "The file is damaged, incomplete or not from T3 Code."
                         ) from None
    if missing == len(files):
        raise _not_found()
    return replies, content.hexdigest()


# Reading one file


class _Json:
    """A JSON text, read piece by piece: real files can be larger than half a gigabyte."""

    def __init__(self, file: BinaryIO):
        self._file = io.TextIOWrapper(file, "utf-8")
        self._text, self._at = "", 0

    def _more(self) -> bool:
        kept = self._text[self._at:]
        if len(kept) > LONGEST_VALUE:
            raise _too_large()
        # Twice as much each time, so that a long value is not tried again too often.
        piece = self._file.read(min(max(CHUNK, len(kept)), LONGEST_VALUE + 1 - len(kept)))
        self._text, self._at = kept + piece, 0
        return piece != ""

    def peek(self) -> str:
        """The next character that is not a space, or "" at the end."""
        while True:
            self._at = _SPACE.match(self._text, self._at).end()
            if self._at < len(self._text):
                return self._text[self._at]
            if not self._more():
                return ""

    def take(self, allowed: str) -> str:
        found = self.peek()
        if not found or found not in allowed:
            raise _Broken
        self._at += 1
        return found

    def value(self) -> Any:
        self.peek()
        while True:
            try:
                value, end = _decode(self._text, self._at)
            except RecursionError:
                raise _Broken from None
            except ValueError:
                pass  # cut off here, or broken
            else:
                if end < len(self._text):  # a number at the edge can go on
                    self._at = end
                    return value
            if not self._more():
                raise _Broken

    def members(self) -> Iterator[str]:
        """The keys of an object. The caller must read each value before it asks for the next."""
        self.take("{")
        if self.peek() == "}":
            self.take("}")
            return
        while True:
            key = self.value()
            if not isinstance(key, str):
                raise _Broken
            self.take(":")
            yield key
            if self.take(",}") == "}":
                return

    def detach(self) -> None:
        self._file.detach()  # closing the file is up to whoever opened it


def _read(file: BinaryIO) -> _Replies:
    text = _Json(file)
    try:
        return _document(text)
    finally:
        text.detach()


def _document(text: _Json) -> _Replies:
    found: dict[tuple[Any, int], tuple] = {}
    about: dict[str, Any] = {}
    sound = True
    for key in text.members():
        if key == "files" and text.peek() == "{":
            about[key] = None
            for _ in text.members():  # the name is the path of a log
                log = text.value()
                # The version comes after this. A newer one may look different without being
                # damaged, so go on to find out.
                sound = sound and _add_log(log, found)
        else:
            value = text.value()
            if key in ("version", "models", "files"):
                about[key] = value
            sound = sound and key != "files"  # then it is not an object
    if text.peek():
        raise _Broken

    version = about.get("version")
    if "files" not in about or type(version) is not int:
        raise _error("import_not_t3", "This is not a usage file from T3 Code.")
    if version not in VERSIONS:
        raise _error("import_unsupported", (
            "This T3 Code file is newer than this Burnglass can read." if version > VERSIONS[-1]
            else "This T3 Code file is too old. Update T3 Code, open its usage page, and try again."))
    models = about.get("models")
    if not sound or not isinstance(models, list):
        raise _Broken
    replies: _Replies = {}
    while found:  # empties one while it fills the other, so that memory holds them once
        (key, number), reply = found.popitem()
        if number >= len(models) or not isinstance(models[number], str):
            raise _Broken
        _join(replies, (key, models[number]), reply)
    return replies


def _add_log(log: Any, found: dict) -> bool:
    """Adds the replies of one log when Claude Code wrote it. False: the entry is broken."""
    if not isinstance(log, dict):
        return False
    if log.get("p") != "claude":
        return True
    rows, tail = log.get("r"), log.get("t")
    if not isinstance(rows, list) or not isinstance(tail, list):
        return False
    for row in rows + tail:
        if not isinstance(row, list):
            return False
        if len(row) == 3 and "session" in log:
            continue  # says that a fork repeats replies of a log that came before
        if len(row) < 11:
            return False
        at, model, fresh, read, write, output, key = *row[:2], *row[3:7], row[8]
        hour = row[13] if len(row) > 13 else 0
        counts = (fresh, read, write, output, hour)
        if (type(at) not in (int, float) or type(model) is not int or model < 0
                or not (key is None or isinstance(key, str))
                or any(type(n) is not int or not 0 <= n <= MOST_TOKENS for n in counts)):
            return False
        reply = (at, fresh, read, max(write, hour), hour, output)
        if key is None:
            key = reply[:4] + reply[5:]  # a copy of the line gets the same one, marked or not
        _join(found, (key, model), reply)
    return True


# Counting


def _join(replies: dict, key: tuple, reply: tuple) -> None:
    """Forks and both files repeat replies: the earliest time and the highest counts are right."""
    old = replies.get(key)
    if old and old != reply:
        reply = (min(old[0], reply[0]), *map(max, old[1:], reply[1:]))
    replies[key] = reply


def _per_day(replies: _Replies) -> tuple[list[DayUsage], bool]:
    """Rows for the archive, and whether replies were left out for an impossible date."""
    today, left_out = local_day(time.time()), False
    rows: dict[tuple[str, str, int], tuple[Tokens, int]] = {}
    for (_, model), (at, fresh, read, write, hour, output) in _advisors_joined(replies):
        tokens = Tokens(fresh, read, write - hour, hour, output)
        if model in ("", SYNTHETIC) or not model.isprintable() or not tokens.total:
            continue
        try:
            day = local_day(at / 1000)
        except (ValueError, OverflowError, OSError):
            day = ""
        if not day or not plausible(day, today):
            left_out = True
            continue
        place = (day, model, prompt_band(tokens))
        sums, count = rows.get(place, (Tokens(), 0))
        rows[place] = (sums + tokens, count + 1)
    return [DayUsage(day, model, tokens, count, band)
            for (day, model, band), (tokens, count) in rows.items()], left_out


def _advisors_joined(replies: _Replies) -> Iterator[tuple[tuple, tuple]]:
    """T3 Code numbers an advisor's calls. As in our own logs, they are one reply per model."""
    advisors: _Replies = {}
    for (key, model), reply in replies.items():
        if isinstance(key, str) and (match := _ADVISOR.fullmatch(key)):
            at, *sums = advisors.get((match[1], model), reply[:1] + (0,) * 5)
            advisors[match[1], model] = (min(at, reply[0]), *map(sum, zip(sums, reply[1:])))
        else:
            yield (key, model), reply
    yield from advisors.items()
