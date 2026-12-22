"""The use case: what the inbox's readings mean right now, as one `Snapshot` every control draws from."""

from __future__ import annotations

from dataclasses import dataclass, field

from ..domain import usage
from ..domain.readings import MOD, STATUS_LINE, Reading
from .ports import Clock, Inbox, InboxContents


@dataclass(frozen=True)
class Snapshot:
    """Everything the controls show, at `now`."""

    now: float = 0.0
    configured: bool = False  # False until a bridge has created the inbox
    location: str = ""
    windows: dict[str, usage.WindowReading] = field(default_factory=dict)  # by kind, not yet reset
    context: Reading | None = None  # the session used last
    today: usage.Today = usage.Today(None, 0)
    sessions: usage.Sessions = usage.Sessions()
    last_seen: dict[str, float] = field(default_factory=dict)  # when each source last wrote
    acknowledged_at: float | None = None  # the last press of a sessions key

    @property
    def unanswered(self) -> bool:
        """A session waits for the person, and nobody acknowledged it since the wait began."""
        s = self.sessions
        if not s.waiting:
            return False
        return self.acknowledged_at is None or (s.waiting_since or 0.0) > self.acknowledged_at

    @property
    def has_readings(self) -> bool:
        return bool(self.last_seen)


def build(contents: InboxContents, now: float, day_start: float, acknowledged_at: float | None = None) -> Snapshot:
    readings = contents.readings
    last_seen: dict[str, float] = {}
    for r in readings:
        last_seen[r.source] = max(last_seen.get(r.source, 0.0), r.written_at)
    return Snapshot(
        now=now,
        configured=contents.configured,
        location=contents.location,
        windows=usage.latest_windows(readings, now),
        context=usage.latest_context(readings),
        today=usage.today(readings, day_start),
        sessions=usage.sessions(readings, now),
        last_seen={k: last_seen[k] for k in (STATUS_LINE, MOD) if k in last_seen},
        acknowledged_at=acknowledged_at,
    )


def read(inbox: Inbox, clock: Clock, acknowledged_at: float | None = None) -> Snapshot:
    """Read the inbox and build the snapshot."""
    now = clock.now()
    return build(inbox.read(), now, clock.day_start(now), acknowledged_at)
