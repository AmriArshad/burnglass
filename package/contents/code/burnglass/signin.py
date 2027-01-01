"""Sign-in (feature 9): `claude auth login` in the user's own terminal.

Burnglass takes no part in the sign-in itself. It opens a window, and learns only when the command
ended and with which exit code. docs/plan.md ("Signing in") has the reasons.

There are two sides. `open_window` is the widget's side: it opens the terminal and waits. `window`
runs inside the terminal and starts the login. They meet in a private folder with a named pipe.
Some terminals hand the window to a program that is open already and end at once, so the end of
the terminal's own process says nothing. The pipe closes when our side in the window ends, in
whatever way, so nothing has to be asked again and again.
"""

from __future__ import annotations

import configparser
import json
import os
import re
import select
import shlex
import shutil
import signal
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from .contract import BurnglassError
from .limits import find_claude, login_environment

START_SECONDS = 30  # for a terminal to show its window
WAIT_SECONDS = 3600  # for the user
CLOSE_SECONDS = 5  # the window stays this long after a sign-in that worked

WINDOW_SCRIPT = Path(__file__).resolve().parent.parent / "sign_in_window.py"

# After the user's own choice. Konsole comes first, because KDE's programs fall back to it too.
TERMINALS = (
    "konsole", "xdg-terminal-exec", "x-terminal-emulator", "ghostty", "kitty", "alacritty", "foot",
    "wezterm", "ptyxis", "gnome-terminal", "kgx", "xfce4-terminal", "xterm",
)
# What stands between a terminal and the command that it must run. The others know `-e`, which is
# also what KDE's programs use.
BEFORE_COMMAND = {
    "xdg-terminal-exec": [], "ptyxis": ["--"], "gnome-terminal": ["--"], "kgx": ["--"],
    "xfce4-terminal": ["-x"], "mate-terminal": ["-x"], "terminator": ["-x"],
}
# systemd ends everything that Plasma's shell started when the shell restarts. So the window gets
# a scope of its own, as KDE does for programs from the menu.
OWN_SCOPE = ("systemd-run", "--user", "--scope", "--quiet", "--collect", "--slice=app.slice", "--")
SYSTEMD = Path("/run/systemd/system")  # is there when systemd runs this computer


# --- The widget's side


def open_window() -> dict:
    """Opens the window, waits until the login command ended, and returns the `sign_in` part."""
    program = find_claude()
    if program is None:
        return {"result": "no_claude", "command": None}
    try:
        result = _ask_in_window(program)
    except OSError as error:
        raise BurnglassError("sign_in", "internal", "The sign-in could not be started.") from error
    return {"result": result, "command": _to_type(program)}


def _ask_in_window(program: str) -> str:
    runtime = os.environ.get("XDG_RUNTIME_DIR", "")
    place = runtime if os.path.isabs(runtime) and os.access(runtime, os.W_OK) else None
    with tempfile.TemporaryDirectory(prefix="burnglass-", dir=place) as folder:
        # In a file, because some terminals change the words of a command. The environment of a
        # terminal that is open already can be another one, and then the login would go elsewhere.
        (Path(folder) / "login.json").write_text(json.dumps({
            "program": program, "config_dir": os.environ.get("CLAUDE_CONFIG_DIR")}))
        os.mkfifo(Path(folder) / "news", 0o600)
        news = os.open(Path(folder) / "news", os.O_RDONLY | os.O_NONBLOCK | os.O_CLOEXEC)
        try:
            words = [sys.executable or "python3", str(WINDOW_SCRIPT), folder]
            if not _start_terminal(words, news):
                return "no_terminal"
            return _wait_for_end(news)
        finally:
            os.close(news)


def _start_terminal(words: list[str], news: int) -> bool:
    """True as soon as our side runs inside a window."""
    deadline = time.monotonic() + START_SECONDS
    for terminal in _terminals():
        name = os.path.basename(terminal[0])
        command = [*terminal, *BEFORE_COMMAND.get(name, ["-e"]), *words]
        for scope in _scopes():
            try:
                process = subprocess.Popen(
                    [*scope, *command], cwd=Path.home(), start_new_session=True,
                    stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            except OSError:
                continue
            while time.monotonic() < deadline:
                failed = process.poll()  # before looking at the pipe, so that no news is missed
                if select.select([news], [], [], 0.1)[0]:
                    return True
                if failed:
                    break
            else:
                return False  # it may still come, so do not open a second one
    return False


def _wait_for_end(news: int) -> str:
    deadline = time.monotonic() + WAIT_SECONDS
    heard = b""
    while (left := deadline - time.monotonic()) > 0:
        if not select.select([news], [], [], left)[0]:
            break
        piece = os.read(news, 100)
        heard += piece
        if b"done\n" in heard:
            return "done"
        if b"failed\n" in heard or not piece:  # no piece: the window is gone
            return "failed"
    return "waiting"


def _scopes() -> list[tuple[str, ...]]:
    """With a scope first. Without one it is better than not at all."""
    known = SYSTEMD.is_dir() and shutil.which(OWN_SCOPE[0])
    return [OWN_SCOPE, ()] if known else [()]


def _terminals() -> list[list[str]]:
    """The terminals of this computer, the user's own choice first."""
    chosen = [_exec_of(_kde_setting("TerminalService")), _words(_kde_setting("TerminalApplication"))]
    found: list[list[str]] = []
    for words in [*chosen, *([name] for name in TERMINALS)]:
        if words and words not in found and shutil.which(words[0]):
            found.append(words)
    return found


def _kde_setting(key: str) -> str:
    """Default programs in the system settings. Plasma always brings this command."""
    try:
        return subprocess.run(
            ["kreadconfig6", "--file", "kdeglobals", "--group", "General", "--key", key],
            stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
            timeout=5, text=True, errors="replace").stdout.strip()
    except (OSError, subprocess.TimeoutExpired):
        return ""


def _exec_of(service: str) -> list[str]:
    """The command in an application's .desktop file."""
    if not re.fullmatch(r"[\w.-]+", service):
        return []
    home = os.environ.get("XDG_DATA_HOME") or str(Path.home() / ".local" / "share")
    folders = os.environ.get("XDG_DATA_DIRS") or "/usr/local/share:/usr/share"
    for folder in [home, *folders.split(":")]:
        file = Path(folder) / "applications" / (service.removesuffix(".desktop") + ".desktop")
        entry = configparser.RawConfigParser(strict=False, delimiters=("=",))
        try:
            if entry.read(file, encoding="utf-8"):
                return _words(entry.get("Desktop Entry", "Exec", fallback=""))
        except (configparser.Error, UnicodeDecodeError):
            continue
    return []


def _words(command: str) -> list[str]:
    try:
        words = shlex.split(command)
    except ValueError:
        return []
    return [word for word in words if not re.fullmatch(r"%[a-zA-Z]", word)]


def _to_type(program: str) -> str:
    """The same login for the user to type. The full place, as their shell may not know it."""
    home = str(Path.home()) + "/"
    place = ("~/" + shlex.quote(program.removeprefix(home)) if program.startswith(home)
             else shlex.quote(program))
    return f"{place} auth login"


# --- Inside the terminal


def window(folder: str) -> int:
    """Runs the login, says how it ended, and lets the user read it."""
    # Ctrl+C and a closed window reach the login too. Wait for its own end in both cases, so that
    # the widget never starts another `claude` while this one still ends. The login gets the normal
    # signals back, because a program does not inherit a handler.
    for number in (signal.SIGINT, signal.SIGHUP, signal.SIGPIPE):
        signal.signal(number, lambda *_: None)
    try:
        login = json.loads((Path(folder) / "login.json").read_text())
        news = os.open(Path(folder) / "news", os.O_WRONLY | os.O_NONBLOCK | os.O_CLOEXEC)
    except (OSError, ValueError):
        _say("Burnglass stopped waiting for this window. Close it and press Sign in again.")
        _pause(None)
        return 1
    _tell(news, "started")
    program = login["program"]
    _say("Burnglass opened this window to sign in to Claude Code.",
         f"It runs: {_to_type(program)}", "")
    try:
        code = subprocess.run(
            [program, "auth", "login"], cwd=Path.home(),
            env=login_environment(program, login["config_dir"])).returncode
    except OSError:
        code = 127
    _tell(news, "done" if code == 0 else "failed")
    os.close(news)
    if code == 0:
        _say("", "Signed in. Burnglass reads your limits now. This window closes by itself.")
        _pause(CLOSE_SECONDS)
    else:
        _say("", "The sign-in did not finish. Press Enter to close this window.")
        _pause(None)
    return 0


def _tell(news: int, word: str) -> None:
    try:
        os.write(news, word.encode() + b"\n")
    except OSError:
        pass  # the widget is gone; the login goes on without it


def _say(*lines: str) -> None:
    try:
        print(*lines, sep="\n", flush=True)
    except OSError:
        pass  # the window is closed


def _pause(seconds: float | None) -> None:
    """Until the user presses Enter, or the time is over."""
    try:
        if select.select([sys.stdin], [], [], seconds)[0]:
            sys.stdin.readline()
    except (OSError, ValueError):
        pass
