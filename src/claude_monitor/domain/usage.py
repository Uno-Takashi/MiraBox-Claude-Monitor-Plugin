"""Combining readings: the newest reading of each rate-limit window, the latest session, today's estimated cost and
the sessions' states, and how a share of a window is classified."""

from __future__ import annotations

import math
from collections.abc import Iterable
from dataclasses import dataclass

from .readings import BUSY, IDLE, MOD, WAITING, RateWindow, Reading

STALE_AFTER = 15 * 60  # a reading older than this is shown dimmed, with its age

NORMAL = "normal"
NEAR = "near"
LIMIT = "limit"


@dataclass(frozen=True)
class WindowReading:
    """A window and when it was read."""

    window: RateWindow
    captured_at: float
    source: str

    def stale(self, now: float) -> bool:
        return now - self.captured_at > STALE_AFTER


def latest_windows(readings: Iterable[Reading], now: float) -> dict[str, WindowReading]:
    """The newest reading of every window that has not reset yet, by kind."""
    best: dict[str, WindowReading] = {}
    for r in readings:
        for w in r.windows:
            if w.expired(now):
                continue
            seen = best.get(w.kind)
            if seen is None or r.captured_at > seen.captured_at:
                best[w.kind] = WindowReading(w, r.captured_at, r.source)
    return best


def latest_by_session(readings: Iterable[Reading]) -> dict[str, Reading]:
    """The newest reading of each session (from either source)."""
    best: dict[str, Reading] = {}
    for r in readings:
        seen = best.get(r.session_id)
        if seen is None or r.captured_at > seen.captured_at:
            best[r.session_id] = r
    return best


def latest_context(readings: Iterable[Reading]) -> Reading | None:
    """The newest reading that reports a context window: the session used last."""
    with_context = [r for r in readings if r.context_percent is not None and not r.ended]
    return max(with_context, key=lambda r: r.captured_at, default=None)


@dataclass(frozen=True)
class Today:
    """The sessions read since local midnight and their estimated cost (each session's latest cost, summed)."""

    cost_usd: float | None  # None when no session read today reported a cost
    sessions: int


def today(readings: Iterable[Reading], day_start: float) -> Today:
    """Each session's latest reading since `day_start`; costs from the newest reading that has one."""
    costs: dict[str, tuple[float, float]] = {}  # session -> (captured_at, cost)
    sessions: set[str] = set()
    for r in readings:
        if r.captured_at < day_start:
            continue
        sessions.add(r.session_id)
        if r.cost_usd is not None:
            seen = costs.get(r.session_id)
            if seen is None or r.captured_at > seen[0]:
                costs[r.session_id] = (r.captured_at, r.cost_usd)
    total = sum(cost for _, cost in costs.values()) if costs else None
    return Today(total, len(sessions))


@dataclass(frozen=True)
class Sessions:
    """How many sessions are busy, waiting for the person, or idle, as the mod reports them."""

    busy: int = 0
    waiting: int = 0
    idle: int = 0
    waiting_since: float | None = None  # when the most recent wait began

    @property
    def total(self) -> int:
        return self.busy + self.waiting + self.idle


def sessions(readings: Iterable[Reading]) -> Sessions:
    """The states of the sessions the mod reports (its newest reading per session); ended sessions do not count."""
    latest: dict[str, Reading] = {}
    for r in readings:
        if r.source != MOD or r.state is None:
            continue
        seen = latest.get(r.session_id)
        if seen is None or r.captured_at > seen.captured_at:
            latest[r.session_id] = r
    counts = {BUSY: 0, WAITING: 0, IDLE: 0}
    waiting_since: float | None = None
    for r in latest.values():
        if r.ended or r.state is None or r.state.status not in counts:
            continue
        counts[r.state.status] += 1
        if r.state.status == WAITING:
            since = r.state.since if r.state.since is not None else r.captured_at
            waiting_since = since if waiting_since is None else max(waiting_since, since)
    return Sessions(counts[BUSY], counts[WAITING], counts[IDLE], waiting_since)


def level(percent: float, threshold: int) -> str:
    """LIMIT at 100 % or more, NEAR from `threshold` percent, else NORMAL."""
    if percent >= 100:
        return LIMIT
    return NEAR if percent >= threshold else NORMAL


def shown_percent(percent: float) -> int:
    """The share as a whole percent, rounded down (99.6 % is not yet the limit), at least 0."""
    return max(0, math.floor(percent))
