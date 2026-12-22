"""What the bridges report: one `Reading` per Claude Code session and source, with the plan's rate-limit windows.

Two official sources write readings into the plugin's inbox (docs/service.md):

- the status line bridge (`STATUS_LINE`): Claude Code's status line input, forwarded by a small script;
- the companion Claude Code mod (`MOD`): `$.session.usage()` and `session.state`, written by the mod.

A rate-limit window is account-wide: the 5-hour window and the weekly window are shared by every Claude surface,
so the newest reading of a window from any session is the current one (see `usage`).
"""

from __future__ import annotations

from dataclasses import dataclass

STATUS_LINE = "statusline"
MOD = "mod"
SOURCES = (STATUS_LINE, MOD)

FIVE_HOUR = "five_hour"
SEVEN_DAY = "seven_day"
WINDOW_SECONDS = {FIVE_HOUR: 5 * 3600, SEVEN_DAY: 7 * 86400}  # how long each window lasts

BUSY = "busy"
WAITING = "waiting"
IDLE = "idle"
STATUSES = (BUSY, WAITING, IDLE)


@dataclass(frozen=True)
class RateWindow:
    """One rate-limit window as Claude Code reports it: how much of it is used and when it resets."""

    kind: str  # FIVE_HOUR, SEVEN_DAY, or another kind Claude Code reports (a gateway's spend limit)
    percent: float  # 0 to 100 (above 100 only for an exceeded spend limit)
    resets_at: float | None = None  # Unix time in seconds; None when not reported

    def expired(self, now: float) -> bool:
        """True once the window has reset: Claude Code drops such a window too."""
        return self.resets_at is not None and self.resets_at <= now

    def seconds_left(self, now: float) -> float | None:
        return None if self.resets_at is None else max(0.0, self.resets_at - now)

    def elapsed(self, now: float) -> float | None:
        """How much of the window's time has gone by, 0 to 1 (the pace mark); None for a window of unknown length."""
        length = WINDOW_SECONDS.get(self.kind)
        left = self.seconds_left(now)
        if length is None or left is None:
            return None
        return min(1.0, max(0.0, 1.0 - left / length))


@dataclass(frozen=True)
class SessionState:
    """What a session is doing, as the mod reports it (Claude Code's `session.state`)."""

    status: str  # BUSY, WAITING or IDLE
    waiting_for: str | None = None  # "permission prompt", "input needed", ... while WAITING
    since: float | None = None  # Unix time of the change to this status (on the plugin's clock)
    key: str = ""  # what identifies this wait across reads (the session and the mod's own start time)


@dataclass(frozen=True)
class Reading:
    """One report of one session by one source."""

    source: str  # STATUS_LINE or MOD
    session_id: str
    environment: str  # where the session runs: "windows", "wsl-Ubuntu", "linux", "darwin" or "unknown"
    captured_at: float  # Unix time in seconds when these figures were measured (or last changed)
    windows: tuple[RateWindow, ...] = ()
    cost_usd: float | None = None  # the session's cost so far, Claude Code's estimate at list prices
    context_percent: float | None = None  # how full the session's context window is
    model: str | None = None
    state: SessionState | None = None  # the mod only
    ended: bool = False  # the mod only: the session has ended
    updated_at: float | None = None  # when the source last wrote it (a rewrite of old figures moves only this)

    @property
    def written_at(self) -> float:
        return self.captured_at if self.updated_at is None else self.updated_at

    def window(self, kind: str) -> RateWindow | None:
        return next((w for w in self.windows if w.kind == kind), None)
