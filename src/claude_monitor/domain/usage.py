"""Combining readings: the current reading of each rate-limit window, the session used last, today's estimated cost
and the sessions' states, and how a share of a window is classified.

Times: `Reading.captured_at` is when a reading's figures were measured (the mod's `session.measure`) or last changed
(a status line file whose figures differ from before); `Reading.written_at` is when the source last wrote it. Claude
Code rewrites old figures (the status line's `refreshInterval`, a mode change, the mod on a state change), so which
figures are current is decided by the figures themselves and their measure time, never by the write time alone.
"""

from __future__ import annotations

import math
from collections.abc import Iterable
from dataclasses import dataclass

from .readings import BUSY, IDLE, MOD, WAITING, RateWindow, Reading

STALE_AFTER = 15 * 60  # a reading older than this is shown dimmed, with its age
SAME_WINDOW = 120  # seconds: reset times this close belong to the same window
STATE_EXPIRES = 3 * 3600  # a busy or waiting state not written again for this long counts as idle (a crashed session)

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


def _current(candidates: list[WindowReading]) -> WindowReading:
    """The current reading of one window kind.

    A window's usage only grows until it resets, and a later reset time means a newer window. So: the readings of the
    window with the latest reset time (reset times within SAME_WINDOW count as one), the highest share among them, and
    as its time the newest measurement of that share. Without reset times: the newest measurement.
    """
    timed = [(c.window.resets_at, c) for c in candidates if c.window.resets_at is not None]
    if not timed:
        return max(candidates, key=lambda c: c.captured_at)
    latest = max(resets for resets, _ in timed)
    group = [c for resets, c in timed if latest - resets <= SAME_WINDOW]
    top = max(c.window.percent for c in group)
    return max((c for c in group if c.window.percent == top), key=lambda c: c.captured_at)


def latest_windows(readings: Iterable[Reading], now: float) -> dict[str, WindowReading]:
    """The current reading of every window that has not reset yet, by kind (see `_current`)."""
    by_kind: dict[str, list[WindowReading]] = {}
    for r in readings:
        for w in r.windows:
            if not w.expired(now):
                by_kind.setdefault(w.kind, []).append(WindowReading(w, r.captured_at, r.source))
    return {kind: _current(candidates) for kind, candidates in by_kind.items()}


def latest_by_session(readings: Iterable[Reading]) -> dict[str, Reading]:
    """The last written reading of each session (from either source)."""
    best: dict[str, Reading] = {}
    for r in readings:
        seen = best.get(r.session_id)
        if seen is None or r.written_at > seen.written_at:
            best[r.session_id] = r
    return best


def latest_context(readings: Iterable[Reading]) -> Reading | None:
    """The reading with the newest measured context window: the session used last."""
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


def sessions(readings: Iterable[Reading], now: float | None = None) -> Sessions:
    """The states of the sessions the mod reports (its last written reading per session); ended sessions do not
    count, and a busy or waiting state the mod has not written again for STATE_EXPIRES counts as idle."""
    latest: dict[str, Reading] = {}
    for r in readings:
        if r.source != MOD or r.state is None:
            continue
        seen = latest.get(r.session_id)
        if seen is None or r.written_at > seen.written_at:
            latest[r.session_id] = r
    counts = {BUSY: 0, WAITING: 0, IDLE: 0}
    waiting_since: float | None = None
    for r in latest.values():
        if r.ended or r.state is None or r.state.status not in counts:
            continue
        status = r.state.status
        if now is not None and status != IDLE and now - r.written_at > STATE_EXPIRES:
            status = IDLE
        counts[status] += 1
        if status == WAITING:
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
