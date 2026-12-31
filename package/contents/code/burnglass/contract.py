"""The types that the backend modules pass to each other. See docs/data.md."""

from __future__ import annotations

from dataclasses import dataclass, field, fields

CONTRACT_VERSION = 1

# Some API prices are higher for a prompt over one of these sizes, in tokens.
PROMPT_BANDS = (100_000, 200_000)


@dataclass(frozen=True)
class Tokens:
    """Token counts by type. The types do not overlap, so their sum is the total."""

    input: int = 0  # input that no cache served
    cache_read: int = 0
    cache_write_5m: int = 0
    cache_write_1h: int = 0
    output: int = 0  # thinking tokens are part of this

    @property
    def total(self) -> int:
        return sum(getattr(self, f.name) for f in fields(self))

    def __add__(self, other: Tokens) -> Tokens:
        return Tokens(*(getattr(self, f.name) + getattr(other, f.name) for f in fields(self)))

    def highest(self, other: Tokens) -> Tokens:
        """The highest value of each field, for one reply that is logged several times."""
        return Tokens(*(max(getattr(self, f.name), getattr(other, f.name)) for f in fields(self)))

    def as_dict(self) -> dict[str, int]:
        return {f.name: getattr(self, f.name) for f in fields(self)} | {"total": self.total}


def prompt_band(tokens: Tokens) -> int:
    """The largest limit in PROMPT_BANDS that the prompt of one reply is over, or 0.

    Only for one whole reply, after its log lines are joined. The band of a sum means nothing.
    """
    prompt = tokens.total - tokens.output  # cached tokens count too
    return max((limit for limit in PROMPT_BANDS if prompt > limit), default=0)


@dataclass(frozen=True)
class Reply:
    """One reply from Claude, already joined from all its log lines."""

    key: str  # stable and unique for the reply, in every file that repeats it
    day: str  # local day, from days.local_day()
    model: str
    tokens: Tokens


@dataclass(frozen=True)
class DayUsage:
    """What one model used on one local day, in replies of one prompt band."""

    day: str
    model: str
    tokens: Tokens
    replies: int
    band: int = 0  # from prompt_band(); 0 also when only daily totals are known


@dataclass(frozen=True)
class Cost:
    """API list price for some tokens, in US dollars."""

    usd: float
    cache_savings_usd: float  # price without a cache, minus usd


@dataclass(frozen=True)
class Meter:
    """One limit, as Claude Code reported it."""

    kind: str  # the server's word: session, weekly_all, weekly_scoped, ...
    percent: float  # 0 to 100
    resets_at: int | None  # Unix seconds
    group: str = ""
    scope: str | None = None  # display name of the model or surface
    severity: str = "normal"  # the server's word: normal, warning, critical, ...
    active: bool = False


@dataclass(frozen=True)
class Problem:
    """Something that went wrong, safe to show and to log: no paths, names or text from logs."""

    source: str  # limits, tokens, archive, cost, import or backend
    code: str  # listed in docs/data.md
    message: str

    def as_dict(self) -> dict[str, str]:
        return {"source": self.source, "code": self.code, "message": self.message}


class BurnglassError(Exception):
    """Raise this for a failure that the user must hear about."""

    def __init__(self, source: str, code: str, message: str):
        super().__init__(message)
        self.problem = Problem(source, code, message)


@dataclass(frozen=True)
class LimitState:
    """All that is known about Claude Code, the sign-in and the limits."""

    installed: bool | None = None  # None: not checked yet
    signed_in: bool | None = None
    plan: str | None = None
    status: str = "none"  # none, ok, failed or no_plan; docs/data.md says when
    read_at: int | None = None  # when the meters were read, not when we last tried
    next_try_at: int | None = None
    meters: tuple[Meter, ...] = ()
    problems: tuple[Problem, ...] = ()


@dataclass(frozen=True)
class ScanResult:
    """New or changed replies, plus the marks that let the next scan skip what was read."""

    replies: tuple[Reply, ...] = ()
    marks: dict = field(default_factory=dict)  # JSON-safe; only tokens.py knows its shape
    problems: tuple[Problem, ...] = ()
