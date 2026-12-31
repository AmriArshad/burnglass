"""Limit reader (feature 3): limits and sign-in state, through the `claude` command only.

docs/data.md has the rules, docs/plan.md has what was found out about the command. The output
of `claude` can hold the account's email address and text about sessions, so nothing from it is
kept or shown except the fields that are picked here one by one.
"""

from __future__ import annotations

import json
import os
import re
import selectors
import shutil
import signal
import subprocess
import threading
import time
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import asdict, dataclass, replace
from datetime import datetime
from pathlib import Path

from . import store
from .contract import BurnglassError, LimitState, Meter, Problem

FILE = "limits.json"
FILE_VERSION = 1

STATUS_SECONDS = 20
USAGE_SECONDS = 45
MAX_OUTPUT = 4_000_000  # bytes; a normal answer has about 7000
MAX_METERS = 50

MIN_INTERVAL = 60  # Claude Code itself repeats a reading that is less than a minute old
MAX_BACK_OFF = 3600
CLOCK_SLACK = 5  # seconds that two widgets may disagree by, through rounding

# Where `claude` can be when PATH lacks it. Plasma's PATH often lacks what a shell adds.
HOME_FOLDERS = (
    ".local/bin",  # Anthropic's own installer
    ".claude/local",  # its older place
    "bin", ".npm-global/bin", ".npm-packages/bin", ".bun/bin", ".volta/bin",
    ".local/share/pnpm", ".local/share/mise/shims", ".asdf/shims",
)
SYSTEM_FOLDERS = ("/usr/local/bin", "/usr/bin", "/opt/claude-code/bin")

STATUS_COMMAND = ("auth", "status", "--json")
# Safe mode keeps the user's sign-in, proxy and privacy settings, but starts no hooks, plugins or
# commands of their own. Without it, a command that the user called "usage" would run instead,
# and use tokens.
USAGE_COMMAND = (
    "-p", "/usage", "--output-format", "stream-json", "--verbose", "--safe-mode",
    "--no-session-persistence", "--strict-mcp-config", "--setting-sources", "user",
)

MESSAGES = {
    "claude_missing": "Claude Code was not found.",
    "signed_out": "Claude Code is not signed in.",
    "claude_timeout": "Claude Code did not answer in time.",
    "claude_failed": "Claude Code could not be asked for the limits.",
    "no_report": "Claude Code answered without the limits.",
    "rate_limited": "Claude Code may not ask for the limits again yet.",
    "limits_unreadable": "The saved limits cannot be read.",
}


class _Failed(Exception):
    """A try that ended without limits. The code is one of MESSAGES."""

    def __init__(self, code: str, wait: int | None = None):
        super().__init__(code)
        self.code = code
        self.wait = wait  # seconds until the next try, instead of the normal back-off


@dataclass(frozen=True)
class _Saved:
    state: LimitState = LimitState()
    tried_at: int | None = None
    failures: int = 0  # in a row


# --- The two functions that the other modules use


def load(now: int) -> LimitState:
    """The state that the last refresh saved. Quick: starts no program."""
    try:
        return _read_saved().state
    except (OSError, ValueError) as error:
        raise _unreadable() from error


def refresh(now: int, interval: int, opened: bool, force: bool) -> LimitState:
    """Asks Claude Code when a reading is due, saves the result and returns it. Slow.

    `interval` is the wanted number of seconds between readings. `opened` means that the user
    just opened the drop-down, so a reading may come sooner. Back-off wins over both. `force`
    means that the user just signed in or asked for a reading: it wins over back-off.
    """
    interval = max(interval, MIN_INTERVAL)
    started = time.monotonic()
    try:
        with store.locked("limits"):
            # Another widget may have made a reading while this one waited for the lock.
            now += int(time.monotonic() - started)
            try:
                saved = _read_saved()
            except (OSError, ValueError):
                saved = _Saved()  # the new reading replaces it
            if force or _is_due(saved, now, interval, opened):
                saved = _try(saved, now, interval)
            else:
                # The interval may have changed since, and the widget waits for next_try_at.
                next_try = _next_try(saved, interval)
                if next_try == saved.state.next_try_at:
                    return saved.state
                saved = replace(saved, state=replace(saved.state, next_try_at=next_try))
            try:
                store.write_json(FILE, {"version": FILE_VERSION} | asdict(saved))
            except OSError:
                problem = Problem("limits", "limits_unreadable", "The limits cannot be saved.")
                return replace(saved.state, problems=(*saved.state.problems, problem))
            return saved.state
    except OSError as error:  # no folder, or no lock
        raise _unreadable() from error


# --- When to read


def _is_due(saved: _Saved, now: int, interval: int, opened: bool) -> bool:
    tried, next_try = saved.tried_at, _next_try(saved, interval)
    if tried is None or next_try is None:
        return True
    if tried > now + CLOCK_SLACK:  # the clock was set back
        return True
    if opened and saved.state.status in ("ok", "no_plan"):
        next_try = min(next_try, tried + MIN_INTERVAL)
    return now >= next_try


def _next_try(saved: _Saved, interval: int) -> int | None:
    """Back-off stays as it was saved. A normal wait follows the interval of today."""
    if saved.tried_at is None:
        return None
    if saved.state.status in ("ok", "no_plan"):
        return saved.tried_at + interval
    latest = saved.tried_at + MAX_BACK_OFF
    return min(saved.state.next_try_at or latest, latest)


def _back_off(code: str, failures: int, interval: int) -> int:
    if code in ("claude_missing", "signed_out"):
        return min(interval, MAX_BACK_OFF)  # a check on this computer; nobody to spare
    return min(interval * 2 ** min(failures - 1, 10), MAX_BACK_OFF)


# --- One try


def _try(saved: _Saved, now: int, interval: int) -> _Saved:
    """Reads the limits. A failure keeps the last good meters with their own time."""
    known = LimitState()
    failures = 0
    try:
        program = find_claude()
        if program is None:
            known = LimitState(installed=False)
            raise _Failed("claude_missing")
        known = LimitState(installed=True)
        with _empty_folder() as folder, _stoppable():
            environment, signed_in, plan = _sign_in(program, folder)
            known = LimitState(installed=True, signed_in=signed_in, plan=plan)
            if signed_in is False:
                raise _Failed("signed_out")
            output = _run([program, *USAGE_COMMAND], folder, environment, USAGE_SECONDS)
        meters = _meters(output, may_have_no_plan=signed_in is True and plan is None)
        if meters is None:
            state = replace(known, status="no_plan")
        else:
            # `now` is from before the question, so the age is never too young by our doing.
            state = replace(known, signed_in=True, status="ok", read_at=now, meters=meters)
        wait = interval
    except _Failed as failed:
        failures = saved.failures + 1
        wait = failed.wait or _back_off(failed.code, failures, interval)
        state = replace(
            known,
            status="failed",
            read_at=saved.state.read_at,
            meters=saved.state.meters,
            problems=(Problem("limits", failed.code, MESSAGES[failed.code]),),
        )
    return _Saved(replace(state, next_try_at=now + wait), now, failures)


def find_claude() -> str | None:
    home = Path.home()
    folders = [Path(p) for p in os.environ.get("PATH", "").split(os.pathsep) if os.path.isabs(p)]
    folders += [home / name for name in HOME_FOLDERS] + [Path(name) for name in SYSTEM_FOLDERS]
    nvm = Path(os.environ.get("NVM_DIR") or home / ".nvm")
    folders += sorted(nvm.glob("versions/node/*/bin"), key=_version_of, reverse=True)
    for folder in folders:
        program = folder / "claude"
        if program.is_file() and os.access(program, os.X_OK):
            return str(program)
    return None


def _version_of(folder: Path) -> list[int]:
    return [int(n) for n in re.findall(r"\d+", folder.parent.name)]


def _environment(program: str) -> dict[str, str]:
    environment = dict(os.environ)
    # A `claude` from npm can need the `node` beside it.
    environment["PATH"] = os.pathsep.join(
        filter(None, [os.path.dirname(program), environment.get("PATH") or os.defpath]))
    environment["DISABLE_AUTOUPDATER"] = "1"  # not in a run that may be stopped halfway
    return environment


def _sign_in(program: str, folder: Path) -> tuple[dict[str, str], bool | None, str | None]:
    """The environment to ask in, whether Claude Code is signed in there, and the plan."""
    environment = _environment(program)
    # `claude -p` always uses ANTHROPIC_API_KEY, but a normal session asks first. With a key, the
    # limits of the plan are not shown. So try the user's own sign-in first. With a gateway
    # (ANTHROPIC_BASE_URL) the key belongs to that, so leave both alone.
    if environment.get("ANTHROPIC_API_KEY") and not environment.get("ANTHROPIC_BASE_URL"):
        without_key = {k: v for k, v in environment.items() if k != "ANTHROPIC_API_KEY"}
        signed_in, plan = _auth_status(program, folder, without_key)
        if signed_in:
            return without_key, signed_in, plan
    return environment, *_auth_status(program, folder, environment)


def _auth_status(
    program: str, folder: Path, environment: dict[str, str]
) -> tuple[bool | None, str | None]:
    """Signed in or not, and the plan. The rest, such as the email address, is dropped here."""
    # The exit code is 1 when signed out, so it is no sign of a failure.
    output = _run([program, *STATUS_COMMAND], folder, environment, STATUS_SECONDS)[1]
    answer = _json(output)
    if not isinstance(answer, dict) or not isinstance(answer.get("loggedIn"), bool):
        return None, None
    plan = answer.get("subscriptionType")
    if not isinstance(plan, str) or not re.fullmatch(r"[A-Za-z0-9_ -]{1,40}", plan):
        plan = None
    return answer["loggedIn"], plan


# --- Running a program that may hang, talk forever or start others


def _run(
    command: list[str], folder: Path, environment: dict[str, str], seconds: float
) -> tuple[int, bytes]:
    """Exit code and output. Ends everything that the program started, whatever happens."""
    deadline = time.monotonic() + seconds
    try:
        process = subprocess.Popen(
            command, cwd=folder, env=environment, start_new_session=True,
            stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    except OSError as error:
        raise _Failed("claude_failed") from error
    output = bytearray()
    try:
        with process.stdout as pipe, selectors.DefaultSelector() as selector:
            os.set_blocking(pipe.fileno(), False)
            selector.register(pipe, selectors.EVENT_READ)
            pipe_open = True
            while True:
                # A program that it left behind can hold the pipe open, so look at both.
                ended = _has_ended(process)
                while pipe_open and len(output) <= MAX_OUTPUT:
                    try:
                        piece = os.read(pipe.fileno(), 65536)
                    except BlockingIOError:
                        break
                    output += piece
                    if not piece:
                        selector.unregister(pipe)
                        pipe_open = False
                    if time.monotonic() >= deadline:
                        break
                if len(output) > MAX_OUTPUT:
                    raise _Failed("claude_failed")
                if ended:
                    break
                if time.monotonic() >= deadline:
                    raise _Failed("claude_timeout")
                selector.select(0.05)
    finally:
        # The process is not reaped yet, so its number cannot belong to another group by now.
        try:
            os.killpg(process.pid, signal.SIGKILL)
        except (ProcessLookupError, PermissionError):
            pass
        process.wait()
    return process.returncode, bytes(output)


def _has_ended(process: subprocess.Popen) -> bool:
    """As poll(), but leaves the process there, so that its group can still be ended safely."""
    options = os.WEXITED | os.WNOHANG | os.WNOWAIT
    return os.waitid(os.P_PID, process.pid, options) is not None


@contextmanager
def _empty_folder() -> Iterator[Path]:
    """A private folder without anything in it, so that no project settings are found.

    Only one reading runs at a time, because of the lock.
    """
    folder = store.data_dir() / "empty"
    shutil.rmtree(folder, ignore_errors=True)
    try:
        folder.mkdir(mode=0o700)
    except OSError as error:
        raise _Failed("claude_failed") from error
    try:
        yield folder
    finally:
        shutil.rmtree(folder, ignore_errors=True)


@contextmanager
def _stoppable() -> Iterator[None]:
    """When Burnglass itself is told to stop, ends `claude` too instead of leaving it behind."""
    if threading.current_thread() is not threading.main_thread():
        yield
        return

    def stop(number: int, frame: object) -> None:
        raise SystemExit(128 + number)

    before = {number: signal.signal(number, stop) for number in (signal.SIGTERM, signal.SIGHUP)}
    try:
        yield
    finally:
        for number, handler in before.items():
            signal.signal(number, handler)


# --- Reading the answer. The shape is experimental, so expect anything


def _json(text: bytes) -> object:
    try:
        return json.loads(text)
    except (ValueError, RecursionError):
        return None


def _meters(answer: tuple[int, bytes], may_have_no_plan: bool) -> tuple[Meter, ...] | None:
    """The meters, or None when Claude Code answered that there is no plan to have limits."""
    exit_code, output = answer
    message = result = None
    for line in output.splitlines():
        event = _json(line)
        if not isinstance(event, dict):
            continue
        if event.get("type") == "assistant":
            message = event
        elif event.get("type") == "result":
            result = event
    if result is not None and result.get("num_turns"):
        # Not the local command: this went to a model. Do that as rarely as possible.
        raise _Failed("claude_failed", wait=MAX_BACK_OFF)

    report = message.get("usage_report") if message else None
    limits = report.get("rate_limits") if isinstance(report, dict) else None
    rows = limits.get("limits") if isinstance(limits, dict) else None
    if isinstance(rows, list):
        meters = tuple(filter(None, map(_meter, rows[:MAX_METERS])))
        if rows and not meters:
            raise _Failed("no_report")
        return meters

    # Do not read percentages from the text of the answer: when the server does not answer, the
    # text repeats readings of up to an hour ago and does not say so. The report leaves them out.
    if exit_code != 0 or message is None or result is None or result.get("is_error"):
        raise _Failed("claude_failed")
    if re.search(r"\brate limited until\b|\busage endpoint is rate limited\b", _text(message)):
        raise _Failed("rate_limited")
    if report is None and may_have_no_plan:
        return None
    raise _Failed("no_report")


def _text(message: dict) -> str:
    inner = message.get("message")
    content = inner.get("content") if isinstance(inner, dict) else None
    parts = content if isinstance(content, list) else []
    return "\n".join(p["text"] for p in parts
                     if isinstance(p, dict) and isinstance(p.get("text"), str))


def _meter(row: object) -> Meter | None:
    """One row, or None when it does not say what it is about or how much is used."""
    if not isinstance(row, dict):
        return None
    kind, percent = _word(row.get("kind")), row.get("percent")
    if kind is None or isinstance(percent, bool) or not isinstance(percent, (int, float)):
        return None
    if not 0 <= percent < 1e9:  # this also stops NaN and Infinity
        return None
    return Meter(
        kind=kind,
        percent=min(percent, 100),
        resets_at=_moment(row.get("resets_at")),
        group=_word(row.get("group")) or "",
        scope=_scope(row.get("scope")),
        severity=_word(row.get("severity")) or "normal",
        active=row.get("is_active") is True,
    )


def _word(value: object) -> str | None:
    """Short text on one line, or None."""
    if not isinstance(value, str):
        return None
    clean = " ".join("".join(c if c.isprintable() else " " for c in value[:200]).split())
    return clean[:60] or None


def _scope(scope: object) -> str | None:
    if not isinstance(scope, dict):
        return None
    for part in (scope.get("model"), scope.get("surface")):
        name = _word(part.get("display_name")) if isinstance(part, dict) else None
        if name:
            return name
    return None


def _moment(value: object) -> int | None:
    """ISO 8601 to Unix seconds. Without a time zone the moment is not known."""
    try:
        moment = datetime.fromisoformat(value) if isinstance(value, str) else None
        return int(moment.timestamp()) if moment and moment.tzinfo else None
    except (ValueError, OverflowError):
        return None


# --- The saved file


def _unreadable() -> BurnglassError:
    return BurnglassError("limits", "limits_unreadable", MESSAGES["limits_unreadable"])


def _read_saved() -> _Saved:
    """What the last try saved. Raises OSError or ValueError when it cannot be read."""
    try:
        data = store.read_json(FILE)
        if data is None:
            return _Saved()
        if data["version"] != FILE_VERSION:
            raise ValueError("another version")
        state = dict(data["state"])
        state["meters"] = tuple(Meter(**meter) for meter in state["meters"])
        state["problems"] = tuple(Problem(**problem) for problem in state["problems"])
        saved = _Saved(LimitState(**state), data["tried_at"], data["failures"])
        # The document works with these, so a wrong type must not get that far.
        meters = saved.state.meters
        times = [saved.tried_at, saved.state.read_at, saved.state.next_try_at]
        times += [m.resets_at for m in meters]
        numbers = [m.percent for m in meters] + [saved.failures]
        words = [w for m in meters for w in (m.kind, m.group, m.severity, m.scope or "")]
        if not (all(t is None or type(t) is int for t in times)
                and all(type(n) in (int, float) for n in numbers)
                and all(type(w) is str for w in words)):
            raise ValueError("a wrong type")
        return saved
    except (KeyError, TypeError, AttributeError, RecursionError) as error:
        raise ValueError("not a saved reading") from error
