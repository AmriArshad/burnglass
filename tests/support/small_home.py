"""Writes a made-up home folder of a new user: one reply today, and a `claude` that answers at once.

    python3 -m tests.support.small_home FOLDER

The history of a new user loads much faster than the sample data, so the drop-down gets its
heights in quick succession. scripts/check.sh opens the real panel with it.
"""

import json
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

from .fake_claude import limits, row, signed_in
from .log_tree import BIG, assistant

PROGRAM = """#!/bin/sh
here=$(dirname "$0")
case " $* " in
    *" auth "*) cat "$here/status" ;;
    *" --version "*) echo "2.1.358 (Claude Code)" ;;
    *) cat "$here/usage" ;;
esac
"""


def build(home: Path) -> None:
    now = datetime.now(timezone.utc)
    logs = home / ".claude" / "projects" / "made-up"
    logs.mkdir(parents=True)
    reply = assistant(now - timedelta(seconds=90), 1, BIG, (1200, 90000, 5000, 2000, 3000))
    (logs / "session.jsonl").write_text(json.dumps(reply) + "\n", encoding="utf-8")
    folder = home / ".local" / "bin"
    folder.mkdir(parents=True)
    (folder / "claude").write_text(PROGRAM, encoding="utf-8")
    (folder / "claude").chmod(0o755)
    (folder / "status").write_text(signed_in()["text"], encoding="utf-8")
    later = {kind: (now + timedelta(hours=hours)).isoformat() for kind, hours in
             (("session", 2.2), ("weekly_all", 80), ("weekly_scoped", 80))}
    (folder / "usage").write_text(limits(
        row("session", 42, resets_at=later["session"]),
        row("weekly_all", 27, resets_at=later["weekly_all"]),
        row("weekly_scoped", 12, resets_at=later["weekly_scoped"],
            scope={"model": {"display_name": "Opus"}}))["text"], encoding="utf-8")


if __name__ == "__main__":
    build(Path(sys.argv[1]))
