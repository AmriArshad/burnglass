"""Local days. The only place that turns a time into a day."""

from __future__ import annotations

from datetime import date, datetime, timedelta


def local_day(at: float) -> str:
    """The day (YYYY-MM-DD) on the computer's own clock at this Unix time."""
    return datetime.fromtimestamp(at).date().isoformat()


def add_days(day: str, count: int) -> str:
    return (date.fromisoformat(day) + timedelta(days=count)).isoformat()


def day_range(first: str, last: str) -> list[str]:
    """Every day from first to last, both included."""
    start, end = date.fromisoformat(first), date.fromisoformat(last)
    return [(start + timedelta(days=n)).isoformat() for n in range((end - start).days + 1)]
