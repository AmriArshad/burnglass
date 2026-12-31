"""History archive (feature 6): daily totals that outlive the logs.

Stub: it keeps nothing. docs/data.md has the rules.
"""

from __future__ import annotations

from .contract import DayUsage, Reply


def load_marks() -> dict:
    """The marks from the last scan that was saved, or {}."""
    return {}


def add(replies: tuple[Reply, ...], marks: dict) -> None:
    """Saves replies and marks together or not at all. The same reply twice counts once."""


def add_import(source: str, file_id: str, usage: list[DayUsage]) -> int:
    """Merges days from another program. Returns how many days gained tokens."""
    return 0


def daily() -> list[DayUsage] | None:
    """Everything kept, one row per day, model and prompt band, oldest day first. Quick.

    None: no scan or import was ever saved, so nothing is known. []: saved, and it was empty.
    """
    return None
