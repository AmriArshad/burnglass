"""Made-up data for screenshots and tests. Every number here is invented.

The same state, time and time zone always give the same document. The document says
`"sample": "<state>"`, and the widget marks it on the screen.
"""

from __future__ import annotations

import random

from .contract import Cost, DayUsage, LimitState, Meter, Problem, Tokens
from .days import add_days, local_day

NOW = 1799928000  # 14 January 2027, 12:00 UTC
MINUTE, HOUR, DAY = 60, 3600, 86400

BIG, MIDDLE, SMALL = "claude-opus-4-1-20250805", "claude-sonnet-4-5-20250929", "claude-haiku-4-5"
UNPRICED = "claude-sample-9"  # does not exist
_PRICES = {BIG: 10.0, MIDDLE: 4.0, SMALL: 1.0}  # invented, per million input tokens
PRICE_TABLE = {"date": "2027-01-01", "source": "made-up sample prices"}

STATES = {
    "normal": "all limits well below full, more than a year of history",
    "first-run": "Claude Code is signed in, nothing has been read yet",
    "claude-missing": "Claude Code is not installed",
    "signed-out": "Claude Code is not signed in; an old reading and history exist",
    "stale": "the last reading is hours old and the last try failed",
    "near": "the 5-hour limit is nearly used",
    "reached": "the weekly limit is reached",
    "no-price": "one model has no known price",
    "unreadable": "the saved history cannot be read, the limits can",
    "no-plan": "signed in, but without a plan that has limits",
}


def price_of(model: str, tokens: Tokens, day: str, band: int) -> Cost | None:
    """An invented price with the usual shape: cheap cache reads, dearer cache writes."""
    base = _PRICES.get(model)
    if base is None:
        return None
    t = tokens
    units = t.input + t.cache_read * 0.1 + t.cache_write_5m * 1.25 + t.cache_write_1h * 2
    uncached = t.total - t.output
    return Cost(
        usd=(units + t.output * 5) * base / 1e6,
        cache_savings_usd=(uncached - units) * base / 1e6,
    )


def _history(today: str, length: int, extra_model: bool) -> list[DayUsage]:
    rng = random.Random("burnglass")
    rows = []
    for back in range(length - 1, -1, -1):
        day = add_days(today, -back)
        growth = 1.4 - back / length
        quiet = rng.random() < 0.18  # days off
        for model, weight in ((BIG, 1.0), (MIDDLE, 0.6), (SMALL, 0.25), (UNPRICED, 0.4)):
            size = rng.uniform(0.3, 1.7) * growth * weight  # drawn even when it is not used
            if quiet and back or model == UNPRICED and not (extra_model and back < 12):
                continue
            tokens = Tokens(
                input=int(90_000 * size),
                cache_read=int(9_000_000 * size),
                cache_write_5m=int(420_000 * size),
                cache_write_1h=int(160_000 * size),
                output=int(110_000 * size),
            )
            rows.append(DayUsage(day, model, tokens, replies=1 + int(120 * size)))
    return rows


def _meters(now: int, session: float, week: float, scoped: float) -> tuple[Meter, ...]:
    def severity(percent: float) -> str:
        return "critical" if percent >= 95 else "warning" if percent >= 80 else "normal"

    week_end = now + 3 * DAY + 5 * HOUR
    return (
        Meter("session", session, now + 2 * HOUR + 13 * MINUTE, "session", None,
              severity(session), session >= week),
        Meter("weekly_all", week, week_end, "weekly", None, severity(week), week > session),
        Meter("weekly_scoped", scoped, week_end, "weekly", "Opus", severity(scoped)),
    )


def build(state: str, now: int) -> tuple[LimitState, list[DayUsage] | None, list[Problem]]:
    """What limits.load() and archive.daily() would return in this state, and the problems."""
    if state not in STATES:
        raise ValueError(f"unknown sample state: {state}")
    rows = _history(local_day(now), 400, extra_model=state == "no-price")

    def limits(session: float, week: float, scoped: float) -> LimitState:
        return LimitState(
            True, True, "max", "ok", now - 2 * MINUTE, now + 3 * MINUTE,
            _meters(now, session, week, scoped),
        )

    def old(hours: int, **known) -> LimitState:
        """The last good reading, some hours after it was made. Its 5-hour window is over."""
        read = now - hours * HOUR
        return LimitState(installed=True, status="failed", read_at=read,
                          meters=_meters(read, 64, 38, 21), **known)

    if state == "first-run":
        return LimitState(installed=True, signed_in=True, plan="max"), None, []
    if state == "claude-missing":
        problem = Problem("limits", "claude_missing", "Claude Code was not found.")
        return LimitState(installed=False, status="failed", problems=(problem,)), [], []
    if state == "signed-out":
        problem = Problem("limits", "signed_out", "Claude Code is not signed in.")
        return old(26, signed_in=False, problems=(problem,)), rows, []
    if state == "no-plan":
        return LimitState(True, True, None, "no_plan"), rows, []
    if state == "stale":
        problem = Problem("limits", "claude_timeout", "Claude Code did not answer in time.")
        known = {"signed_in": True, "plan": "max", "next_try_at": now + 20 * MINUTE}
        return old(3, problems=(problem,), **known), rows, []
    if state == "unreadable":
        problem = Problem("archive", "archive_unreadable", "The saved history cannot be read.")
        return limits(42, 27, 12), None, [problem]
    if state == "near":
        return limits(91, 47, 33), rows, []
    if state == "reached":
        return limits(58, 100, 72), rows, []
    return limits(42, 27, 12), rows, []
