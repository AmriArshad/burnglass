"""Where Burnglass keeps its files, and how it writes them safely."""

from __future__ import annotations

import fcntl
import json
import os
import tempfile
import time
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
    handle = _open_lock(name, data_dir())
    try:
        fcntl.flock(handle, fcntl.LOCK_EX)
        yield
    finally:
        os.close(handle)


# The window of a sign-in holds a lock of its own, so that every widget can tell that it is open,
# also after Plasma's shell has restarted.


@contextmanager
def signing_in(folder: Path) -> Iterator[None]:
    """Held while a login runs. Several windows can hold it at once.

    `folder` is the data_dir() of the widget. The one of a terminal can be another.
    """
    handle = _open_lock("sign-in", folder)
    try:
        fcntl.flock(handle, fcntl.LOCK_SH)
        os.utime(handle)
        yield
    finally:
        os.close(handle)


def sign_in_age() -> float | None:
    """Seconds since the newest sign-in window opened. None when no window is open."""
    try:
        handle = os.open(data_dir() / "sign-in.lock", os.O_RDWR | os.O_CLOEXEC)
    except OSError:
        return None  # nobody ever signed in from here
    try:
        # One at a time, or two that look at once would take each other for a window.
        with locked("sign-in-look"):
            if _is_free(handle):
                return None
            return time.time() - os.fstat(handle).st_mtime
    except OSError:
        return None  # a full disk; no reason to hold back a reading
    finally:
        os.close(handle)


def _is_free(handle: int) -> bool:
    try:
        fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        return False
    fcntl.flock(handle, fcntl.LOCK_UN)
    return True


def _open_lock(name: str, folder: Path) -> int:
    folder.mkdir(parents=True, exist_ok=True, mode=0o700)
    return os.open(folder / f"{name}.lock", os.O_RDWR | os.O_CREAT | os.O_CLOEXEC, 0o600)
