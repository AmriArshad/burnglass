"""Local days. The only place that turns a time into a day."""

from __future__ import annotations

from datetime import date, datetime, timedelta

FIRST_DAY = "2023-01-01"  # before Claude Code existed


def local_day(at: float) -> str:
    """The day (YYYY-MM-DD) on the computer's own clock at this Unix time."""
    return datetime.fromtimestamp(at).date().isoformat()


def plausible(day: str, today: str) -> bool:
    """False for a day that only a wrong clock can give. Tomorrow is fine: people travel."""
    return FIRST_DAY <= day <= add_days(today, 1)


def add_days(day: str, count: int) -> str:
    return (date.fromisoformat(day) + timedelta(days=count)).isoformat()


def day_range(first: str, last: str) -> list[str]:
    """Every day from first to last, both included."""
    start, end = date.fromisoformat(first), date.fromisoformat(last)
    return [(start + timedelta(days=n)).isoformat() for n in range((end - start).days + 1)]
