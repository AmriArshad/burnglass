"""Limit reader (feature 3): limits and sign-in state, through the `claude` command only.

docs/data.md has the rules, docs/plan.md has what was found out about the command. The output
of `claude` can hold the account's email address and text about sessions, so nothing from it is
kept or shown except the fields that are picked here one by one.

Never damage the sign-in. Each `claude` that starts may renew the login, and one that ends before
the new login is saved can sign the user out: the server accepts the old one only once. So:
- `/usage` runs first. It waits for its renewal, `claude auth status` may not.
- `claude auth status` runs rarely, only after `/usage` ended by itself, and without a network.
- Only a `claude` that is far past its own time limits is stopped. Nothing else here stops one,
  also not when Burnglass itself is stopped.
"""

from __future__ import annotations

import json
import os
import re
import selectors
import shutil
import signal
import subprocess
import time
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import asdict, dataclass, replace
from datetime import datetime
from pathlib import Path

from . import scope, store
from .contract import BurnglassError, LimitState, Meter, Problem

FILE = "limits.json"
FILE_VERSION = 1

# With a server that never answers, `/usage` gives up by itself after 37 seconds, of which 30 are
# for renewing the login. A stop signal in that time does not make it save the login first.
USAGE_SECONDS = 180
STATUS_SECONDS = 60  # these commands use no network, so they have nothing to renew
GRACE_SECONDS = 5
MAX_OUTPUT = 4_000_000  # bytes to keep; a normal answer has about 7000
MAX_METERS = 50

MIN_INTERVAL = 60  # Claude Code itself repeats a reading that is less than a minute old
MAX_BACK_OFF = 3600
PLAN_SECONDS = 24 * 3600  # how long a plan name counts before it is asked again
SIGN_IN_SECONDS = 900  # how long readings wait for an open sign-in window
CLOCK_SLACK = 5  # seconds that two widgets may disagree by, through rounding

# Where `claude` can be when PATH lacks it. Plasma's PATH often lacks what a shell adds.
HOME_FOLDERS = (
    ".local/bin",  # Anthropic's own installer
    ".claude/local",  # its older place
    "bin", ".npm-global/bin", ".npm-packages/bin", ".bun/bin", ".volta/bin",
    ".local/share/pnpm", ".local/share/mise/shims", ".asdf/shims",
)
SYSTEM_FOLDERS = ("/usr/local/bin", "/usr/bin", "/opt/claude-code/bin")

# The first version whose answer has the limits as data. Its `usage_report` came with Agent SDK
# 0.3.273. Older ones print text only, and before 2.1.169 they do not know --safe-mode.
OLDEST_VERSION = (2, 1, 273)

# Nothing listens there, so a program with these settings reaches no server.
NO_NETWORK = {name: "http://127.0.0.1:9" for name in (
    "HTTPS_PROXY", "https_proxy", "HTTP_PROXY", "http_proxy", "ALL_PROXY", "all_proxy")
} | {"NO_PROXY": "", "no_proxy": ""}
# As settings too, because `env` in the user's own settings wins over the environment.
STATUS_COMMAND = ("--settings", json.dumps({"env": NO_NETWORK}), "auth", "status", "--json")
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
    "claude_old": "This Claude Code is too old to report limits. "
                  "Update Claude Code to version 2.1.273 or newer.",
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
    plan_at: int | None = None  # when the plan was asked


@dataclass(frozen=True)
class _Answer:
    """What `/usage` said, without the text."""

    meters: tuple[Meter, ...] | None  # None: it gave none that can be used
    has_report: bool  # only a sign-in with a Claude plan gets a report
    rate_limited: bool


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
    means that the user just signed in or asked for a reading: it wins over back-off. It also
    wins over a sign-in window that was just opened, for which the other readings wait.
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
            if not force and _is_login_busy():
                return saved.state
            if force or _is_due(saved, now, interval, opened):
                saved = _try(saved, now, interval, force)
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


def _is_login_busy() -> bool:
    """A reading beside a login did no harm in tests, so this is only care, and it has an end: a
    window that somebody forgot must not stop the readings."""
    age = store.sign_in_age()
    return age is not None and -CLOCK_SLACK <= age < SIGN_IN_SECONDS


def _is_due(saved: _Saved, now: int, interval: int, opened: bool) -> bool:
    tried, next_try = saved.tried_at, _next_try(saved, interval)
    if tried is None or next_try is None:
        return True
    if tried > now + CLOCK_SLACK:  # the clock was set back
        return True
    if opened and any(p.code in ("claude_missing", "claude_old") for p in saved.state.problems):
        return True  # the user may come back from installing it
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
        return min(interval, MAX_BACK_OFF)  # there is no login to ask a server with
    return min(interval * 2 ** min(failures - 1, 10), MAX_BACK_OFF)


# --- One try


def _try(saved: _Saved, now: int, interval: int, force: bool) -> _Saved:
    """Reads the limits. A failure keeps the last good meters with their own time."""
    last = saved.state
    known = LimitState()
    failures, plan_at = 0, saved.plan_at
    try:
        program = find_claude()
        if program is None:
            known = LimitState(installed=False)
            raise _Failed("claude_missing")
        # A failure says nothing about the sign-in, so what was known stays.
        known = LimitState(installed=True, signed_in=last.signed_in, plan=last.plan)
        with _empty_folder() as folder:
            environment = _environment(program)
            answer = _usage(program, folder, _without_key(environment))
            if answer.meters is not None:
                # `now` is from before the question, so the age is never too young by our doing.
                state = replace(known, signed_in=True, status="ok", read_at=now,
                                meters=answer.meters)
                if force or not last.signed_in or _is_old(plan_at, now):
                    # The server just accepted this login, so there is nothing to renew.
                    signed_in, plan = _auth_status(program, folder, _without_key(environment))
                    if signed_in or not last.signed_in:  # else keep the name that was known
                        state = replace(state, plan=plan)
                    plan_at = None if signed_in is None else now  # no answer: ask again next time
            elif answer.has_report:
                known = replace(known, signed_in=True)
                raise _Failed("rate_limited" if answer.rate_limited else "no_report")
            else:
                signed_in, plan = _who(program, folder, environment)
                known, plan_at = LimitState(installed=True, signed_in=signed_in, plan=plan), now
                if signed_in is False:
                    raise _Failed("signed_out")
                if signed_in is None or plan is not None:
                    raise _Failed("rate_limited" if answer.rate_limited else "no_report")
                state = replace(known, status="no_plan")
        wait = interval
    except _Failed as failed:
        failures = saved.failures + 1
        wait = failed.wait or _back_off(failed.code, failures, interval)
        state = replace(
            known,
            status="failed",
            read_at=last.read_at,
            meters=last.meters,
            problems=(Problem("limits", failed.code, MESSAGES[failed.code]),),
        )
    return _Saved(replace(state, next_try_at=now + wait), now, failures, plan_at)


def _is_old(plan_at: int | None, now: int) -> bool:
    return plan_at is None or not 0 <= now - plan_at < PLAN_SECONDS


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


def login_environment(program: str, config_dir: str | None) -> dict[str, str]:
    """For `claude auth login` in a terminal: it must use the same folder as the readings."""
    environment = _environment(program)
    environment.pop("CLAUDE_CONFIG_DIR", None)
    return environment | ({"CLAUDE_CONFIG_DIR": config_dir} if config_dir else {})


def _without_key(environment: dict[str, str]) -> dict[str, str]:
    """`claude -p` always uses ANTHROPIC_API_KEY, but a normal session asks first. With the key,
    the limits of the plan are not shown. With a gateway (ANTHROPIC_BASE_URL) the key belongs to
    that, so leave both alone."""
    if environment.get("ANTHROPIC_BASE_URL"):
        return environment
    return {name: value for name, value in environment.items() if name != "ANTHROPIC_API_KEY"}


def _who(
    program: str, folder: Path, environment: dict[str, str]
) -> tuple[bool | None, str | None]:
    """Signed in or not, and the plan, when `/usage` gave no report. A key alone counts too."""
    without_key = _without_key(environment)
    found = _auth_status(program, folder, without_key)
    if found[0] is False and without_key != environment:
        found = _auth_status(program, folder, environment)
    return found


def _auth_status(
    program: str, folder: Path, environment: dict[str, str]
) -> tuple[bool | None, str | None]:
    """Signed in or not, and the plan. The rest, such as the email address, is dropped here.

    Call this only after `/usage` ended by itself; see the top of this file.
    """
    # The exit code is 1 when signed out, so it is no sign of a failure.
    try:
        answer = _json(
            _run([program, *STATUS_COMMAND], folder, environment | NO_NETWORK, STATUS_SECONDS)[1])
    except _Failed:
        return None, None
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
    """Exit code and output. After `seconds`, ends it and everything that it started.

    When Burnglass is stopped, or fails here, the program goes on and ends by itself.
    """
    deadline = time.monotonic() + seconds  # this clock stands still while the computer sleeps
    try:
        # A restart of Plasma's shell must not stop it either, so it runs outside the shell's group.
        process = scope.start(
            command, "Burnglass asks Claude Code for its limits",
            cwd=folder, env=environment, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    except OSError as error:
        raise _Failed("claude_failed") from error
    output, too_much = bytearray(), False
    with process.stdout as pipe, selectors.DefaultSelector() as selector:
        os.set_blocking(pipe.fileno(), False)
        selector.register(pipe, selectors.EVENT_READ)
        pipe_open = True
        while True:
            # A program that it left behind can hold the pipe open, so look at both.
            ended = _has_ended(process)
            while pipe_open and time.monotonic() < deadline:
                try:
                    piece = os.read(pipe.fileno(), 65536)
                except BlockingIOError:
                    break
                if not piece:
                    selector.unregister(pipe)
                    pipe_open = False
                # Too much is no reason to stop it. Read on, so that it can go on, but forget it.
                too_much = too_much or len(output) + len(piece) > MAX_OUTPUT
                if not too_much:
                    output += piece
            if ended:
                break
            if time.monotonic() >= deadline:
                _end_group(process)
                raise _Failed("claude_timeout")
            selector.select(0.05)
    process.wait()
    if too_much:
        raise _Failed("claude_failed")
    return process.returncode, bytes(output)


def _end_group(process: subprocess.Popen) -> None:
    """Ends a program that hangs, and its children."""
    # It is not reaped until the end, so its number cannot belong to another group by now.
    os.killpg(process.pid, signal.SIGTERM)
    patience = time.monotonic() + GRACE_SECONDS
    while not _has_ended(process) and time.monotonic() < patience:
        time.sleep(0.05)
    os.killpg(process.pid, signal.SIGKILL)
    process.wait()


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


# --- Reading the answer. The shape is experimental, so expect anything


def _json(text: bytes) -> object:
    try:
        return json.loads(text)
    except (ValueError, RecursionError):
        return None


def _usage(program: str, folder: Path, environment: dict[str, str]) -> _Answer:
    """Asks for the limits."""
    exit_code, output = _run([program, *USAGE_COMMAND], folder, environment, USAGE_SECONDS)
    message = result = version = None
    for line in output.splitlines():
        event = _json(line)
        if not isinstance(event, dict):
            continue
        if event.get("type") == "assistant":
            message = event
        elif event.get("type") == "result":
            result = event
        elif event.get("type") == "system":
            version = event.get("claude_code_version") or version
    if result is not None and result.get("num_turns"):
        # Not the local command: this went to a model. Do that as rarely as possible.
        raise _Failed("claude_failed", wait=MAX_BACK_OFF)

    report = message.get("usage_report") if message else None
    limits = report.get("rate_limits") if isinstance(report, dict) else None
    rows = limits.get("limits") if isinstance(limits, dict) else None
    if isinstance(rows, list):
        meters = tuple(filter(None, map(_meter, rows[:MAX_METERS])))
        return _Answer(meters if meters or not rows else None, True, False)

    if report is None and _is_too_old(version or _version(program, folder, environment)):
        raise _Failed("claude_old")
    # Do not read percentages from the text of the answer: when the server does not answer, the
    # text repeats readings of up to an hour ago and does not say so. The report leaves them out.
    if exit_code != 0 or message is None or result is None or result.get("is_error"):
        raise _Failed("claude_failed")
    refused = re.search(
        r"\brate limited until\b|\busage endpoint is rate limited\b", _text(message))
    return _Answer(None, report is not None, refused is not None)


def _version(program: str, folder: Path, environment: dict[str, str]) -> str:
    """Uses no login and no server."""
    output = _run([program, "--version"], folder, environment | NO_NETWORK, STATUS_SECONDS)[1]
    return output[:100].decode(errors="replace")


def _is_too_old(version: object) -> bool:
    """False when the version is not known."""
    if not isinstance(version, str):
        return False
    found = re.match(r"(\d{1,9})\.(\d{1,9})\.(\d{1,9})", version)
    return found is not None and tuple(map(int, found.groups())) < OLDEST_VERSION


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
        saved = _Saved(
            LimitState(**state), data["tried_at"], data["failures"], data["plan_at"])
        # The document works with these, so a wrong type must not get that far.
        meters = saved.state.meters
        times = [saved.tried_at, saved.plan_at, saved.state.read_at, saved.state.next_try_at]
        times += [m.resets_at for m in meters]
        numbers = [m.percent for m in meters] + [saved.failures]
        words = [w for m in meters for w in (m.kind, m.group, m.severity, m.scope or "")]
        if not (all(t is None or type(t) is int for t in times)
                and all(type(n) in (int, float) and 0 <= n < 1e9 for n in numbers)
                and all(type(w) is str for w in words)):
            raise ValueError("a wrong type")
        return saved
    except (KeyError, TypeError, AttributeError, RecursionError) as error:
        raise ValueError("not a saved reading") from error
