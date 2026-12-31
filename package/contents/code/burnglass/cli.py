"""The commands. Each one prints one JSON document on standard output."""

from __future__ import annotations

import argparse
import json
import time
from collections.abc import Sequence
from pathlib import Path

from . import archive, cost, limits, sample, t3import, tokens
from .contract import CONTRACT_VERSION, BurnglassError, Problem
from .days import local_day
from .document import document, history
from .store import claude_dir

COMMANDS = {
    "snapshot": "what is saved now; quick",
    "scan": "read new log lines, then as snapshot; slow the first time",
    "limits": "ask Claude Code for the limits when a reading is due; takes seconds",
    "history": "snapshot plus periods and days for the graph; quick",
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
    parser.add_argument("--path", type=Path, help="import-t3: the file to import")
    parser.add_argument("--sample", choices=sample.STATES, metavar="STATE",
                        help="made-up data, reads and writes nothing: " + ", ".join(sample.STATES))
    parser.add_argument("--now", type=int, metavar="UNIX_SECONDS", help="only with --sample")
    return parser


def _scan() -> list[Problem]:
    result = tokens.scan(claude_dir(), archive.load_marks())
    archive.add(result.replies, result.marks)
    return list(result.problems)


def run(args: argparse.Namespace) -> dict:
    now = int(time.time())
    problems: list[Problem] = []
    imported = None

    if args.sample:
        now = sample.NOW if args.now is None else args.now
        state, rows = sample.build(args.sample, now)
        price_of, prices = sample.price_of, sample.PRICE_TABLE
    else:
        # A failure in one part must not hide what the other parts know.
        if args.command in ("scan", "import-t3"):
            try:
                if args.command == "scan":
                    problems += _scan()
                else:
                    imported = t3import.import_history(args.path)
            except BurnglassError as error:
                problems.append(error.problem)
        if args.command == "limits":
            state = limits.refresh(now, args.interval, args.opened)
        else:
            state = limits.load(now)
        try:
            rows = archive.daily()
        except BurnglassError as error:
            problems.append(error.problem)
            rows = []
        price_of, prices = cost.cost_of, cost.price_table()
        now = int(time.time())  # a slow command must not print an old time

    today = local_day(now)
    result = document(
        command=args.command,
        now=now,
        today=today,
        interval=args.interval,
        state=state,
        today_rows=[row for row in rows if row.day == today],
        has_tokens=bool(rows),
        price_of=price_of,
        problems=problems,
        sample=args.sample,
    )
    if args.command == "history":
        result["history"] = history(rows, today, price_of, prices)
    if args.command == "import-t3":
        result["import"] = imported
    return result


def main(argv: Sequence[str]) -> int:
    parser = _parser()
    args = parser.parse_args(argv)
    if args.now is not None and not args.sample:
        parser.error("--now needs --sample")
    try:
        result, code = run(args), 0
    except Exception as error:  # the widget needs JSON, also when we have a bug
        # Only the type: the text of an error can hold a path or a piece of a log.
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
