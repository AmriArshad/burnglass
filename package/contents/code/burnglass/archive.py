"""History archive (feature 6): daily totals that outlive the logs. docs/data.md has the rules.

One SQLite file. It holds model names, days, token counts and hashes, and no other text.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import secrets
from collections.abc import Iterable, Iterator
from contextlib import contextmanager
from datetime import date
from pathlib import Path
from urllib.parse import quote

from .contract import BurnglassError, DayUsage, Reply, Tokens, prompt_band
from .models import undated_id
from .store import data_dir

try:
    import sqlite3
except ImportError:  # some systems package it apart from Python; the limits work without it
    sqlite3 = None

FILE = "history.sqlite3"
APPLICATION_ID = 0x4275726E  # "Burn": tells our file from any other SQLite file
WAIT = 20  # seconds for another process to finish

_COUNTS = "input, cache_read, cache_write_5m, cache_write_1h, output"
_COUNT_COLUMNS = ", ".join(f"{name} INTEGER NOT NULL" for name in _COUNTS.split(", "))

# Step n takes a file from version n to n + 1, and a new file goes through all of them. Never
# change a step that was released: add one. A change of PROMPT_BANDS needs a step that works out
# `total` again from `reply`.
_STEPS: tuple[tuple[str, ...], ...] = (
    (
        # "id": which archive this is. "marks": from tokens.py, as JSON.
        "CREATE TABLE meta (name TEXT PRIMARY KEY, value TEXT NOT NULL) STRICT, WITHOUT ROWID",
        "CREATE TABLE model (id INTEGER PRIMARY KEY, name TEXT NOT NULL UNIQUE) STRICT",
        # Every reply that was ever counted, so that none can count twice. Days are ordinals.
        f"""CREATE TABLE reply (key ANY PRIMARY KEY, day INTEGER NOT NULL,
            model INTEGER NOT NULL, {_COUNT_COLUMNS}) STRICT, WITHOUT ROWID""",
        # The sums of `reply`, changed in the same transaction, so that reading them is quick.
        f"""CREATE TABLE total (day INTEGER, model INTEGER, band INTEGER, {_COUNT_COLUMNS},
            replies INTEGER NOT NULL, PRIMARY KEY (day, model, band)) STRICT, WITHOUT ROWID""",
        # From other programs, kept apart: our own logs can still grow past them.
        f"""CREATE TABLE imported (day INTEGER, model INTEGER, band INTEGER, {_COUNT_COLUMNS},
            replies INTEGER NOT NULL, PRIMARY KEY (day, model, band)) STRICT, WITHOUT ROWID""",
        "CREATE TABLE import_file (id TEXT PRIMARY KEY) STRICT, WITHOUT ROWID",
    ),
)

# The archive that load_marks() read last in this process.
_marks_from: str | None = None


def load_marks() -> dict:
    """The marks from the last scan that was saved, or {}."""
    global _marks_from
    _marks_from = None
    with _open() as db:
        if db is None:
            return {}
        marks = json.loads(_meta(db, "marks") or "{}")
        if not isinstance(marks, dict):
            raise ValueError
        _marks_from = _meta(db, "id")
        return marks


def add(replies: tuple[Reply, ...], marks: dict) -> None:
    """Saves replies and marks together or not at all. The same reply twice counts once."""
    with _open(writing=True) as db:
        changes: dict[tuple[int, int, int], list[int]] = {}

        def count(day: int, model: int, tokens: Tokens, sign: int) -> None:
            sums = changes.setdefault((day, model, prompt_band(tokens)), [0] * 6)
            for at, value in enumerate((*_counts(tokens), 1)):
                sums[at] += sign * value

        models: dict[str, int] = {}
        for reply in sorted(replies, key=lambda r: r.key):  # in key order SQLite is quicker
            key = _packed(reply.key)
            old = db.execute(f"SELECT day, model, {_COUNTS} FROM reply WHERE key = ?",
                             (key,)).fetchone()
            if old is None:
                if reply.model not in models:
                    models[reply.model] = _model_id(db, reply.model)
                day, model, tokens = _ordinal(reply.day), models[reply.model], reply.tokens
                db.execute("INSERT INTO reply VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                           (key, day, model, *_counts(tokens)))
            else:
                day, model, *counts = old
                before = Tokens(*counts)
                tokens = before.highest(reply.tokens)
                if tokens == before:
                    continue
                db.execute(f"UPDATE reply SET ({_COUNTS}) = (?, ?, ?, ?, ?) WHERE key = ?",
                           (*_counts(tokens), key))
                count(day, model, before, -1)
            count(day, model, tokens, 1)

        _add_up(db, "total", changes)
        db.execute("DELETE FROM total WHERE replies = 0")  # its replies moved to a higher band

        # Marks say what is in the archive they came from. If that one was deleted or exchanged
        # during the scan, they would hide replies that this one does not have.
        if _marks_from not in (None, _meta(db, "id")):
            marks = {}
        text = json.dumps(marks, separators=(",", ":"))
        # Most scans find nothing new. Not every SQLite sees by itself that nothing changes.
        if text != _meta(db, "marks"):
            db.execute("INSERT OR REPLACE INTO meta VALUES ('marks', ?)", (text,))


def add_import(source: str, file_id: str, usage: list[DayUsage]) -> int:
    """Merges days from another program. Returns how many days gained tokens."""
    # Hashed, so that no path or name is stored even if the caller's id has one.
    file = hashlib.sha256(f"{source}\0{file_id}".encode("utf-8", "surrogatepass")).hexdigest()
    with _open(writing=True) as db:
        if db.execute("SELECT 1 FROM import_file WHERE id = ?", (file,)).fetchone():
            return 0
        db.execute("INSERT INTO import_file VALUES (?)", (file,))
        before = _per_day(_merged(db))
        old = _by_model(_rows(db, "imported"))
        for group, rows in _by_model(usage).items():
            if _total(rows) <= _total(old.get(group, [])):
                continue
            for row in old.get(group, []):
                db.execute("DELETE FROM imported WHERE (day, model, band) = (?, ?, ?)",
                           (_ordinal(row.day), _model_id(db, row.model), row.band))
            for row in rows:
                _add_up(db, "imported", {
                    (_ordinal(row.day), _model_id(db, row.model), row.band):
                        [*_counts(row.tokens), row.replies]})
        return sum(total > before.get(day, 0) for day, total in _per_day(_merged(db)).items())


def daily() -> list[DayUsage] | None:
    """Everything kept, one row per day, model and prompt band, oldest day first. Quick.

    None: no scan or import was ever saved, so nothing is known. []: saved, and it was empty.
    """
    with _open() as db:
        return None if db is None else _merged(db)


# Our own logs and imports


def _merged(db: sqlite3.Connection) -> list[DayUsage]:
    """For each day and model our own rows or the imported ones: those with more tokens."""
    own, imported = _rows(db, "total"), _rows(db, "imported")
    if not imported:
        return own
    best = _by_model(own)
    for group, rows in _by_model(imported).items():
        if _total(rows) > _total(best.get(group, [])):
            best[group] = rows
    return sorted((row for rows in best.values() for row in rows),
                  key=lambda r: (r.day, r.model, r.band))


def _by_model(rows: Iterable[DayUsage]) -> dict[tuple[str, str], list[DayUsage]]:
    """Other programs may write the id of the same model in another way, so compare plain ids."""
    groups: dict[tuple[str, str], list[DayUsage]] = {}
    for row in rows:
        groups.setdefault((row.day, undated_id(row.model)), []).append(row)
    return groups


def _total(rows: Iterable[DayUsage]) -> int:
    return sum(row.tokens.total for row in rows)


def _per_day(rows: Iterable[DayUsage]) -> dict[str, int]:
    days: dict[str, int] = {}
    for row in rows:
        days[row.day] = days.get(row.day, 0) + row.tokens.total
    return days


# Rows


def _rows(db: sqlite3.Connection, table: str) -> list[DayUsage]:
    found = db.execute(f"""SELECT day, name, band, replies, {_COUNTS} FROM {table}
                           JOIN model ON model.id = {table}.model ORDER BY day, name, band""")
    return [DayUsage(date.fromordinal(day).isoformat(), name, Tokens(*counts), replies, band)
            for day, name, band, replies, *counts in found.fetchall()]


def _add_up(db: sqlite3.Connection, table: str, changes: dict) -> None:
    columns = f"{_COUNTS}, replies".split(", ")
    db.executemany(
        f"INSERT INTO {table} VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?) ON CONFLICT DO UPDATE SET "
        + ", ".join(f"{name} = {name} + excluded.{name}" for name in columns),
        [(*place, *values) for place, values in changes.items()])


def _model_id(db: sqlite3.Connection, name: str) -> int:
    db.execute("INSERT INTO model (name) VALUES (?) ON CONFLICT DO NOTHING", (name,))
    return db.execute("SELECT id FROM model WHERE name = ?", (name,)).fetchone()[0]


def _meta(db: sqlite3.Connection, name: str) -> str | None:
    row = db.execute("SELECT value FROM meta WHERE name = ?", (name,)).fetchone()
    return row and row[0]


def _counts(tokens: Tokens) -> tuple[int, ...]:
    return (tokens.input, tokens.cache_read, tokens.cache_write_5m, tokens.cache_write_1h,
            tokens.output)


def _ordinal(day: str) -> int:
    return date.fromisoformat(day).toordinal()


def _packed(key: str) -> bytes | str:
    """A key in half the space when it is a hash in hex. Different keys stay different."""
    return bytes.fromhex(key) if re.fullmatch(r"(?:[0-9a-f]{2})+", key) else key


# The file


@contextmanager
def _open(writing: bool = False) -> Iterator[sqlite3.Connection | None]:
    """One transaction: all of it is saved at the end, or nothing after any error or crash.

    None when nothing was ever saved, but only for reading. A file that we cannot read is left as
    it is, because a person may still be able to rescue it.
    """
    if sqlite3 is None:
        raise BurnglassError("archive", "sqlite_missing",
                             "Python's SQLite module is missing, so there is no token history.")
    db = None
    try:
        path = data_dir() / FILE
        if writing:
            path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
            os.close(os.open(path, os.O_RDWR | os.O_CREAT | os.O_CLOEXEC, 0o600))
        else:
            try:
                os.stat(path)
            except FileNotFoundError:
                yield None
                return
        # mode=rw does not create a file, and can finish what a crash left half done.
        db = sqlite3.connect(f"file:{quote(os.fsencode(path))}?mode=rw", uri=True, timeout=WAIT,
                             isolation_level=None)
        # Not WAL: its extra files hold data too, so a copy of the one file would not be enough.
        db.execute("PRAGMA synchronous = FULL")
        # Otherwise a long first scan would keep readers out all the time, not just at its end.
        db.execute("PRAGMA cache_spill = OFF")
        db.execute("BEGIN IMMEDIATE" if writing else "BEGIN")
        version = _version(db, path)
        if version == 0 and not writing:
            yield None
            return
        if version < len(_STEPS):
            if not writing:
                db.execute("ROLLBACK")
                db.execute("BEGIN IMMEDIATE")
                version = _version(db, path)  # another process may have been quicker
            _upgrade(db, version)
        yield db
        db.execute("COMMIT")
    except OSError:
        raise (_not_saved() if writing else _unreadable()) from None
    except sqlite3.Error as error:
        code = getattr(error, "sqlite_errorcode", sqlite3.SQLITE_ERROR) & 0xFF
        if code in (sqlite3.SQLITE_BUSY, sqlite3.SQLITE_LOCKED):
            raise BurnglassError("archive", "archive_busy",
                                 "The token history is in use by another program.") from None
        if writing and code in (sqlite3.SQLITE_FULL, sqlite3.SQLITE_IOERR, sqlite3.SQLITE_READONLY,
                                sqlite3.SQLITE_CANTOPEN, sqlite3.SQLITE_PERM):
            raise _not_saved() from None
        raise _unreadable() from None
    except (ValueError, TypeError, OverflowError):
        if writing:
            raise  # a bug in what we were given
        raise _unreadable() from None  # values that we never write
    finally:
        if db is not None:
            db.close()  # without a COMMIT this undoes everything


def _version(db: sqlite3.Connection, path: Path) -> int:
    """0 for an empty file: a first scan that was cut off leaves one."""
    def pragma(name: str) -> int:
        return db.execute(f"PRAGMA {name}").fetchone()[0]
    version = pragma("user_version")  # this takes the lock, so the size cannot change after it
    if os.stat(path).st_size == 0:
        return 0
    if pragma("application_id") != APPLICATION_ID or version < 1:
        raise _unreadable()
    if version > len(_STEPS):
        raise BurnglassError("archive", "archive_newer",
                             "The token history was written by a newer Burnglass. Update Burnglass.")
    return version


def _upgrade(db: sqlite3.Connection, version: int) -> None:
    for step in _STEPS[version:]:
        for statement in step:
            db.execute(statement)
    if version == 0:
        db.execute(f"PRAGMA application_id = {APPLICATION_ID}")
        db.execute("INSERT INTO meta VALUES ('id', ?)", (secrets.token_hex(8),))
    db.execute(f"PRAGMA user_version = {len(_STEPS)}")


def _unreadable() -> BurnglassError:
    return BurnglassError("archive", "archive_unreadable",
                          "The saved token history could not be read. It was left as it is.")


def _not_saved() -> BurnglassError:
    return BurnglassError("archive", "archive_not_saved",
                          "The token history could not be saved. The disk may be full.")
