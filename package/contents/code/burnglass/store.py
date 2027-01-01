"""Where Burnglass keeps its files, and how it writes them safely."""

from __future__ import annotations

import fcntl
import json
import os
import tempfile
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path


def data_dir() -> Path:
    """Our own folder. XDG says that a relative XDG_DATA_HOME must be ignored."""
    base = os.environ.get("XDG_DATA_HOME", "")
    root = Path(base) if os.path.isabs(base) else Path.home() / ".local" / "share"
    return root / "burnglass"


def claude_dir() -> Path:
    """Claude Code's folder. Only its projects/ logs may be read, never its login."""
    return Path(os.environ.get("CLAUDE_CONFIG_DIR") or Path.home() / ".claude")


def read_json(name: str) -> object | None:
    """A file from data_dir(), or None when it does not exist. Broken JSON raises ValueError."""
    try:
        return json.loads((data_dir() / name).read_text(encoding="utf-8"))
    except FileNotFoundError:
        return None


def write_json(name: str, value: object) -> None:
    """Replaces a file in data_dir() in one step, readable by this user only."""
    folder = data_dir()
    folder.mkdir(parents=True, exist_ok=True, mode=0o700)
    handle, temporary = tempfile.mkstemp(dir=folder, prefix=f".{name}.")
    try:
        with os.fdopen(handle, "w", encoding="utf-8") as out:
            json.dump(value, out, separators=(",", ":"))
            out.flush()
            os.fsync(out.fileno())
        os.replace(temporary, folder / name)
    except BaseException:
        os.unlink(temporary)
        raise


@contextmanager
def locked(name: str) -> Iterator[None]:
    """Holds a lock that other Burnglass processes respect; waits until it is free.

    Two widgets run the same commands. Hold it from reading a file until the new version is
    written. The system frees it when the process ends, also after a crash.
    """
    handle = _open_lock(name)
    try:
        fcntl.flock(handle, fcntl.LOCK_EX)
        yield
    finally:
        os.close(handle)


# A sign-in and a reading must not change the login at the same time, also with two widgets, or
# after Plasma's shell has restarted. So the window of a sign-in holds this lock by itself.


@contextmanager
def signing_in() -> Iterator[None]:
    """Held while a login runs. Several can hold it, one for each window."""
    handle = _open_lock("sign-in")
    try:
        fcntl.flock(handle, fcntl.LOCK_SH)
        yield
    finally:
        os.close(handle)


def is_signing_in() -> bool:
    handle = _open_lock("sign-in")
    try:
        fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        return False
    except BlockingIOError:
        return True
    finally:
        os.close(handle)


def _open_lock(name: str) -> int:
    folder = data_dir()
    folder.mkdir(parents=True, exist_ok=True, mode=0o700)
    return os.open(folder / f"{name}.lock", os.O_RDWR | os.O_CREAT | os.O_CLOEXEC, 0o600)
