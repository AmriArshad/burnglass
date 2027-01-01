"""Writes T3 Code's usage cache for made-up logs, in the shape that docs/data.md describes.

Written by hand from T3 Code's source, without its code: no file that T3 Code itself wrote has
been tested yet. It reads the logs on its own, so a test can compare an import with our reader.
"""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path

from .log_tree import SECRET

OTHER_ROW = [1773140400000, 0, 0, 10**6, 0, 0, 10**6, 0, "other:1", None, 0, None]


def rows_of(line: str) -> list[dict]:
    """What T3 Code keeps of one log line."""
    try:
        entry = json.loads(line)
        message, usage = entry["message"], entry["message"]["usage"]
    except (ValueError, KeyError, TypeError):
        return []
    if entry["type"] != "assistant" or message["model"] == "<synthetic>":
        return []
    ids = message.get("id"), entry.get("requestId")
    key = None if ids == (None, None) else ":".join(x or "" for x in ids)

    def row(model: str, counts: dict, key: str | None) -> dict:
        return {
            "at": round(datetime.fromisoformat(entry["timestamp"]).timestamp() * 1000),
            "model": model, "key": key, "fast": usage.get("speed") == "fast",
            "counts": [counts.get(name, 0) for name in (
                "input_tokens", "cache_read_input_tokens", "cache_creation_input_tokens",
                "output_tokens")],
            "hour": counts.get("cache_creation", {}).get("ephemeral_1h_input_tokens", 0)}

    advisors = [row(step["model"], step, key and f"{key}:advisor:{number}")
                for number, step in enumerate(usage.get("iterations", []))
                if step["type"] == "advisor_message"]
    return [row(message["model"], usage, key), *advisors]


class Cache:
    """One cache document. The tables of names are filled while the logs are added."""

    def __init__(self, version: int = 23):
        self.version = version
        self.models: list[str] = ["gpt-made-up"]
        self.sessions: list[str] = [SECRET]
        self.files: dict[str, dict] = {"/made-up/.codex/a.jsonl": self.entry([OTHER_ROW], p="codex")}
        self._places: dict[str, tuple[str, int, dict]] = {}  # key -> where the reply was written

    @staticmethod
    def entry(rows: list, tail: list = (), **more: object) -> dict:
        return {"s": 1, "m": 1775000000000, "p": "claude", "r": list(rows), "t": list(tail),
                "mr": 0, "o": 0, "gl": 0, "gh": 0, "cs": None} | more

    def row(self, kept: dict) -> list:
        if kept["model"] not in self.models:
            self.models.append(kept["model"])
        row = [kept["at"], self.models.index(kept["model"]), 0, *kept["counts"], 0, kept["key"],
               None, int(kept["fast"]), None]
        return row + ([None, kept["hour"]] if kept["hour"] else [])

    def add_logs(self, root: Path) -> Cache:
        for log in sorted(root.glob("projects/**/*.jsonl")):
            whole, _, tail = log.read_text(encoding="utf-8").rpartition("\n")
            kept: dict = {}
            for line in whole.split("\n"):
                for new in rows_of(line):
                    name = new["key"] or object()
                    if name in kept:  # the highest counts of all lines, and the first time
                        old = kept[name]
                        new["counts"] = [max(x) for x in zip(old["counts"], new["counts"])]
                        new["at"], new["hour"] = old["at"], max(old["hour"], new["hour"])
                    kept[name] = new
            path, rows, more = f"/made-up/{SECRET}/{log.name}", [], {}
            for number, new in enumerate(kept.values()):
                place = self._places.get(new["key"])
                if self.version >= 23 and place and place[2] == new:
                    more["session"] = 0
                    if rows and rows[-1][0] == place[0] and sum(rows[-1][1:]) == place[1]:
                        rows[-1][2] += 1
                    else:
                        rows.append([place[0], place[1], 1])
                else:
                    self._places.setdefault(new["key"], (path, number, new))
                    rows.append(self.row(new))
            self.files[path] = self.entry(rows, [self.row(x) for x in rows_of(tail)], **more)
        return self

    def document(self, **more: object) -> dict:
        return {"files": self.files, "sources": {}, "version": self.version,
                "models": self.models, "sessions": self.sessions} | more

    def write(self, path: Path, **more: object) -> Path:
        path.write_text(json.dumps(self.document(**more), separators=(",", ":")), encoding="utf-8")
        return path


def reply(at_ms: float, output: int, key: str | None = "msg:req", model: str = "claude-opus-4-1",
          hour: int = 0, fresh: int = 0, read: int = 0, write: int = 0) -> dict:
    """One reply for Cache.row()."""
    return {"at": at_ms, "model": model, "key": key, "fast": False, "hour": hour,
            "counts": [fresh, read, write, output]}
