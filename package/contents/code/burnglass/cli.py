"""The commands. Each one prints one JSON document on standard output."""

from __future__ import annotations

import argparse
import json
import time
from collections.abc import Callable, Sequence
from functools import partial
from pathlib import Path
from typing import Any

from . import archive, cost, limits, sample, signin, store, t3import, tokens
from .contract import CONTRACT_VERSION, BurnglassError, LimitState, Problem
from .days import local_day, plausible
from .document import document, history
from .store import claude_dir

COMMANDS = {
    "snapshot": "what is saved now; quick",
    "scan": "read new log lines, then as snapshot; slow the first time",
    "limits": "ask Claude Code for the limits when a reading is due; takes seconds",
    "history": "snapshot plus periods and days for the graph; quick",
    "sign-in": "open a terminal with Claude Code's own login; ends when that ended",
    "import-t3": "import T3 Code's history; may be slow",
}


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="burnglass", description=__doc__)
    parser.add_argument("command", choices=COMMANDS, help="; ".join(
        f"{name}: {text}" for name, text in COMMANDS.items()))
    parser.add_argument("--interval", type=int, default=300, metavar="SECONDS",
                        help="wanted time between limit readings")
    parser.add_argument("--opened", action="store_true",
                        help="limits: the drop-down was just opened")
    parser.add_argument("--force", action="store_true",
                        help="limits: read now, also during back-off")
    parser.add_argument("--path", type=Path, help="import-t3: the file to import")
    parser.add_argument("--sample", choices=sample.STATES, metavar="STATE",
                        help="made-up data, reads and writes nothing: " + ", ".join(sample.STATES))
    parser.add_argument("--now", type=int, metavar="UNIX_SECONDS", help="only with --sample")
    return parser


def _attempt(source: str, problems: list[Problem], work: Callable[[], Any], otherwise: Any) -> Any:
    """Runs one part. When it fails, notes why and goes on, so that the other parts still show."""
    try:
        return work()
    except BurnglassError as error:
        problems.append(error.problem)
    except Exception as error:
        # Only the type: the text of an error can hold a path or a piece of a log.
        message = f"Burnglass had an error ({type(error).__name__})."
        problems.append(Problem(source, "internal", message))
    return otherwise


def _scan() -> list[Problem]:
    result = tokens.scan(claude_dir(), archive.load_marks())
    archive.add(result.replies, result.marks)
    return list(result.problems)


def run(args: argparse.Namespace) -> dict:
    now = int(time.time())
    problems: list[Problem] = []  # about what is saved
    command_problems: list[Problem] = []  # about the work that this command did
    imported = signed = None

    if args.sample:
        now = sample.NOW if args.now is None else args.now
        state, rows, problems = sample.build(args.sample, now)
        price_of, prices = sample.price_of, sample.PRICE_TABLE
    else:
        if args.command == "scan":
            command_problems += _attempt("tokens", command_problems, _scan, [])
        if args.command == "import-t3":
            imported = _attempt("import", command_problems,
                                partial(t3import.import_history, args.path), None)
            command_problems += (imported or {}).pop("problems", [])
        if args.command == "sign-in":
            signed = _attempt("sign_in", command_problems, signin.open_window, None)
        state = None
        if args.command == "limits":
            refresh = partial(limits.refresh, now, args.interval, args.opened, args.force)
            state = _attempt("limits", command_problems, refresh, None)
        if state is None:  # not asked for, or it crashed: the last good reading is still there
            load = partial(limits.load, now)
            state = _attempt("limits", problems, load, LimitState(status="failed"))
        rows = _attempt("archive", problems, archive.daily, None)
        price_of, prices = cost.cost_of, _attempt("cost", problems, cost.price_table, None)
        now = int(time.time())  # a slow command must not print an old time

    today = local_day(now)
    if rows is not None:
        # One reply from a wrong clock would stretch the graph over fifty years.
        rows = [row for row in rows if plausible(row.day, today)]
    result = document(
        command=args.command,
        now=now,
        today=today,
        interval=args.interval,
        state=state,
        rows=rows,
        price_of=price_of,
        problems=problems,
        command_problems=command_problems,
        unreadable=any(p.source in ("limits", "archive") for p in problems),
        sample=args.sample,
    )
    result["sign_in_open"] = not args.sample and store.sign_in_age() is not None
    if args.command == "history":
        result["history"] = history(rows, today, price_of, prices)
    if args.command == "import-t3":
        result["import"] = imported
    if args.command == "sign-in":
        result["sign_in"] = signed
    return result


def main(argv: Sequence[str]) -> int:
    parser = _parser()
    args = parser.parse_args(argv)
    if args.now is not None and not args.sample:
        parser.error("--now needs --sample")
    try:
        result, code = run(args), 0
    except Exception as error:  # the widget needs JSON, also when we have a bug
        problem = Problem("backend", "internal", f"Burnglass had an error ({type(error).__name__}).")
        result = {
            "contract": CONTRACT_VERSION,
            "command": args.command,
            "generated_at": int(time.time()),
            "problems": [problem.as_dict()],
        }
        code = 1
    print(json.dumps(result, separators=(",", ":"), allow_nan=False))
    return code
