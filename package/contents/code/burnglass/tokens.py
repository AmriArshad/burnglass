"""Token reader (feature 2): Claude Code's session logs to replies.

Stub: it reads nothing and says so. docs/data.md has the rules.
"""

from __future__ import annotations

from pathlib import Path

from .contract import Problem, ScanResult


def scan(claude_dir: Path, marks: dict) -> ScanResult:
    """Reads what was added since `marks`. {} means: read everything."""
    problem = Problem("tokens", "not_built", "Reading tokens is not built yet.")
    return ScanResult(marks=marks, problems=(problem,))
