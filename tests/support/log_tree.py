"""Writes a made-up Claude Code folder, and knows what a correct reader must count in it.

The lines have the shape that docs/plan.md describes. All text, names and numbers are invented.
The marker SECRET stands where real logs hold private text: no output may ever contain it.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path

SECRET = "PRIVATE-TEXT-MUST-NOT-LEAK"
BIG, SMALL = "claude-opus-4-1-20250805", "claude-haiku-4-5"

# (input, cache_read, cache_write_5m, cache_write_1h, output)
Counts = tuple[int, int, int, int, int]


@dataclass
class LogTree:
    """A Claude folder on disk, and the right answer for it."""

    root: Path
    # (UTC time, model, counts) of each reply that counts, once
    replies: list[tuple[datetime, str, Counts]] = field(default_factory=list)

    def expected(self, zone) -> dict[tuple[str, str], Counts]:
        """Totals per (local day, model) in this time zone."""
        totals: dict[tuple[str, str], Counts] = {}
        for at, model, counts in self.replies:
            key = (at.astimezone(zone).date().isoformat(), model)
            old = totals.get(key, (0, 0, 0, 0, 0))
            totals[key] = tuple(a + b for a, b in zip(old, counts))
        return totals


def assistant(at: datetime, number: int, model: str, counts: Counts) -> dict:
    """One assistant line of a session log."""
    fresh, read, write_5m, write_1h, output = counts
    return {
        "type": "assistant",
        "timestamp": at.strftime("%Y-%m-%dT%H:%M:%S.000Z"),
        "sessionId": "00000000-0000-4000-8000-000000000001",
        "cwd": f"/made-up/{SECRET}",
        "requestId": f"req_sample{number:04}",
        "message": {
            "id": f"msg_sample{number:04}",
            "role": "assistant",
            "model": model,
            "content": [{"type": "text", "text": SECRET}],
            "usage": {
                "input_tokens": fresh,
                "cache_read_input_tokens": read,
                "cache_creation_input_tokens": write_5m + write_1h,
                "cache_creation": {
                    "ephemeral_5m_input_tokens": write_5m,
                    "ephemeral_1h_input_tokens": write_1h,
                },
                "output_tokens": output,
            },
        },
    }


def build(root: Path) -> LogTree:
    """Writes the tree under root/projects. The same call always writes the same bytes."""
    tree = LogTree(root)
    project = root / "projects" / f"-made-up-{SECRET}"
    subagents = project / "session-a" / "subagents"
    subagents.mkdir(parents=True)

    def utc(*parts: int) -> datetime:
        return datetime(*parts, tzinfo=timezone.utc)

    def reply(at: datetime, number: int, model: str, counts: Counts) -> dict:
        tree.replies.append((at, model, counts))
        return assistant(at, number, model, counts)

    def write(path: Path, lines: list[dict | str], tail: str = "") -> None:
        text = "".join((x if isinstance(x, str) else json.dumps(x)) + "\n" for x in lines)
        path.write_text(text + tail, encoding="utf-8")

    user = {"type": "user", "timestamp": "2026-03-10T09:59:00.000Z",
            "message": {"role": "user", "content": SECRET}}

    # One reply on three lines, with an output count that grows. Only the highest values count.
    noon = utc(2026, 3, 10, 10, 0)
    streamed = [
        assistant(noon, 1, BIG, (100, 5000, 300, 0, 1)),
        assistant(noon, 1, BIG, (100, 5000, 300, 0, 40)),
        reply(noon, 1, BIG, (100, 5000, 300, 0, 250)),
    ]
    second = reply(utc(2026, 3, 10, 11, 0), 2, BIG, (20, 9000, 0, 700, 80))
    write(project / "session-a.jsonl", [
        user, *streamed, second,
        "{ this line is broken",
        "",
        "[1, 2, 3]",
        assistant(utc(2026, 3, 10, 11, 1), 3, "<synthetic>", (0, 0, 0, 0, 0)),
        {"type": "assistant", "timestamp": "2026-03-10T11:02:00.000Z",
         "message": {"id": "msg_no_usage", "model": BIG, "content": []}},
    ])

    # A fork repeats the first session and then goes on. The repeat must not count again.
    write(project / "session-b.jsonl", [
        user, *streamed, second,
        reply(utc(2026, 3, 11, 8, 0), 4, SMALL, (7, 70, 700, 0, 7000)),
    ])

    # A subagent, with cache writes in the old form that does not say which kind they are.
    # Those are 5-minute writes, the only kind that existed then.
    old = reply(utc(2026, 3, 11, 8, 5), 5, SMALL, (11, 0, 500, 0, 22))
    del old["message"]["usage"]["cache_creation"]
    write(subagents / "agent-1.jsonl", [old])

    # Around midnight and the change to summer time in Amsterdam (29 March 2026, 01:00 UTC).
    # The last line is still being written, so it does not count yet.
    unfinished = json.dumps(assistant(utc(2026, 3, 29, 12, 0), 10, BIG, (9, 9, 9, 9, 9)))
    write(project / "session-c.jsonl", [
        reply(utc(2026, 3, 28, 22, 59, 59), 6, BIG, (1, 0, 0, 0, 10)),  # 23:59:59 on the 28th
        reply(utc(2026, 3, 28, 23, 0), 7, BIG, (2, 0, 0, 0, 20)),  # 00:00 on the 29th
        reply(utc(2026, 3, 29, 21, 59, 59), 8, BIG, (4, 0, 0, 0, 40)),  # 23:59:59 on the 29th
        reply(utc(2026, 3, 29, 22, 0), 9, BIG, (8, 0, 0, 0, 80)),  # 00:00 on the 30th
    ], tail=unfinished[: len(unfinished) // 2])
    return tree
