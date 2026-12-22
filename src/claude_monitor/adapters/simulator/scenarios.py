"""Simulated inboxes for demonstrations, tests and the binaries' smoke tests (no Claude Code needed).

`CLAUDE_MONITOR_SIMULATOR=<scenario>` makes the plugin and the command line read one of these instead of the real
inbox. Times are relative to the clock, so a window always resets in the future:

- `normal`: 5-hour window 42 % (resets in 2h 41m), weekly 63 % (3d 4h), two sessions working, one idle
- `near-limit`: 5-hour window 87 % (1h 12m)
- `limit`: 5-hour window 100 % (38m)
- `waiting`: like normal, and one session waits for a permission prompt
- `stale`: the last readings are 25 minutes old
- `empty`: the inbox exists but holds nothing yet
- `not-configured`: no inbox (no bridge has written yet)
"""

from __future__ import annotations

from collections.abc import Callable

from ...application.ports import Clock, InboxContents
from ...domain.readings import BUSY, FIVE_HOUR, IDLE, MOD, SEVEN_DAY, STATUS_LINE, WAITING, RateWindow, Reading
from ...domain.readings import SessionState as State

LOCATION = "simulator"


def _windows(
    now: float, five_hour: float, five_left: float, weekly: float = 63, weekly_left: float = 3 * 86400 + 4 * 3600
):
    return (RateWindow(FIVE_HOUR, five_hour, now + five_left), RateWindow(SEVEN_DAY, weekly, now + weekly_left))


def _sessions(now: float, five_hour: float, five_left: float, waiting: bool = False, age: float = 5) -> tuple:
    at = now - age
    windows = _windows(now, five_hour, five_left)
    first = State(WAITING, "permission prompt", at - 30) if waiting else State(BUSY, None, at - 60)
    return (
        Reading(STATUS_LINE, "sim-terminal", "linux", at, windows, 3.10, 23.0, "Opus"),
        Reading(MOD, "sim-vscode", "windows", at, windows, 1.70, 41.0, "Opus", first),
        Reading(MOD, "sim-desktop", "darwin", at - 60, windows, None, 12.0, "Sonnet", State(BUSY, None, at - 120)),
        Reading(MOD, "sim-idle", "windows", at - 600, (), 0.0, 5.0, "Haiku", State(IDLE, None, at - 600)),
    )


def _normal(now: float) -> InboxContents:
    return InboxContents(_sessions(now, 42, 2 * 3600 + 41 * 60 + 30), True, LOCATION)


def _near(now: float) -> InboxContents:
    return InboxContents(_sessions(now, 87, 3600 + 12 * 60 + 30), True, LOCATION)


def _limit(now: float) -> InboxContents:
    return InboxContents(_sessions(now, 100, 38 * 60 + 30), True, LOCATION)


def _waiting(now: float) -> InboxContents:
    return InboxContents(_sessions(now, 42, 2 * 3600 + 41 * 60 + 30, waiting=True), True, LOCATION)


def _stale(now: float) -> InboxContents:
    return InboxContents(_sessions(now, 42, 2 * 3600 + 16 * 60 + 30, age=25 * 60 + 30), True, LOCATION)


SCENARIOS: dict[str, Callable[[float], InboxContents]] = {
    "normal": _normal,
    "near-limit": _near,
    "limit": _limit,
    "waiting": _waiting,
    "stale": _stale,
    "empty": lambda now: InboxContents((), True, LOCATION),
    "not-configured": lambda now: InboxContents((), False, LOCATION),
}


class SimulatedInbox:
    """An `Inbox` that answers one scenario."""

    def __init__(self, scenario: str, clock: Clock):
        if scenario not in SCENARIOS:
            raise KeyError(scenario)
        self.scenario = scenario
        self._clock = clock

    def read(self) -> InboxContents:
        return SCENARIOS[self.scenario](self._clock.now())


class FixedClock:
    """A clock that stands still (documentation pictures, tests): `now` seconds, the day began 12 hours before."""

    def __init__(self, now: float = 1_800_000_000.0):
        self.time = now

    def now(self) -> float:
        return self.time

    def day_start(self, now: float) -> float:
        return now - 12 * 3600
