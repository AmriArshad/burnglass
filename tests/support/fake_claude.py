"""A stand-in for the `claude` command. It writes down how it was called, then acts out a story.

The real one was watched for its shapes: see "Reading the limits" in docs/plan.md. All values
here are made up.
"""

import json
import sys
from pathlib import Path

SCRIPT = """#!{python}
import json, os, signal, subprocess, sys, time
with open({calls!r}, "a") as out:
    out.write(json.dumps({{
        "args": sys.argv[1:], "cwd": os.getcwd(), "files": os.listdir("."),
        "mode": os.stat(".").st_mode & 0o777, "env": dict(os.environ), "pid": os.getpid(),
        "group": os.getpgrp(), "stdin": sys.stdin.read(),
    }}) + "\\n")
story = json.load(open({story!r}))
part = story["auth" if "auth" in sys.argv else "version" if "--version" in sys.argv else "usage"]
if part.get("only_without_key") and "ANTHROPIC_API_KEY" in os.environ:
    part = part["with_key"]
if part.get("child"):
    child = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"])
    open({child!r}, "w").write(str(child.pid))
if part.get("ignores_stop"):
    signal.signal(signal.SIGTERM, signal.SIG_IGN)
for _ in range(part.get("blocks", 0)):
    sys.stdout.write("x" * 65536)
sys.stdout.write(part.get("text", ""))
sys.stdout.flush()
time.sleep(part.get("sleep", 0))
open({finished!r}, "a").write("x")
sys.exit(part.get("code", 0))
"""


def signed_in(plan="max", method="claude.ai"):
    answer = {"loggedIn": True, "authMethod": method, "email": "someone@example.com",
              "orgName": "Made-up Org"}
    return {"text": json.dumps(answer | ({"subscriptionType": plan} if plan else {}), indent=2)}


SIGNED_OUT = {"text": json.dumps({"loggedIn": False, "authMethod": "none"}, indent=2), "code": 1}


def row(kind="session", percent=42, **more):
    return {"kind": kind, "group": kind.split("_")[0], "percent": percent, "scope": None,
            "resets_at": "2027-01-14T13:33:00.123456+00:00", "severity": "normal",
            "is_active": False} | more


def usage(report=None, text="Session", turns=0, version="2.1.358", **result):
    """What `/usage` prints. `report` is the usage_report; None leaves it out."""
    message = {"type": "assistant", "message": {"content": [{"type": "text", "text": text}]}}
    if report is not None:
        message["usage_report"] = report
    events = [
        {"type": "system", "subtype": "init", "claude_code_version": version},
        message,
        {"type": "result", "subtype": "success", "is_error": False, "num_turns": turns} | result,
    ]
    return {"text": "".join(json.dumps(event) + "\n" for event in events)}


def limits(*rows):
    return usage({"session": {"total_cost_usd": 0}, "rate_limits": {"limits": list(rows)}})


class FakeClaude:
    """Installs the stand-in in `folder` as `claude`, and keeps its notes in `notes`."""

    def __init__(self, folder: Path, notes: Path):
        self.program = folder / "claude"
        self._calls, self._story = notes / "calls", notes / "story"
        self.child, self.finished = notes / "child", notes / "finished"
        folder.mkdir(parents=True, exist_ok=True)
        self.program.write_text(SCRIPT.format(
            python=sys.executable, calls=str(self._calls), story=str(self._story),
            child=str(self.child), finished=str(self.finished)))
        self.program.chmod(0o755)
        self.tell()

    def tell(self, usage=None, auth=None, version="2.1.358"):
        story = {"auth": auth or signed_in(), "usage": usage or limits(row()),
                 "version": {"text": version + " (Claude Code)"}}
        self._story.write_text(json.dumps(story))

    @property
    def calls(self) -> list[dict]:
        if not self._calls.exists():
            return []
        return [json.loads(line) for line in self._calls.read_text().splitlines()]

    @property
    def order(self) -> list[str]:
        """What it was asked, in short."""
        return ["status" if "auth" in args else "usage" if "/usage" in args else args[0]
                for args in (call["args"] for call in self.calls)]

    @property
    def readings(self) -> int:
        return self.order.count("usage")


def alive(pid: int) -> bool:
    try:
        return Path(f"/proc/{pid}/stat").read_text().rsplit(")", 1)[1].split()[0] != "Z"
    except FileNotFoundError:
        return False
