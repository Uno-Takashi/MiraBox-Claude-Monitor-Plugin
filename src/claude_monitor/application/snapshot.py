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
    acknowledged: frozenset[str] = frozenset()  # the waits a sessions key press has acknowledged

    @property
    def unanswered(self) -> bool:
        """A session waits for the person, and nobody acknowledged this wait (a new wait is a new one). Compared by
        identity, not by time: the mod's clock and the plugin's need not agree."""
        return bool(self.sessions.waiting_keys - self.acknowledged)

    @property
    def has_readings(self) -> bool:
        return bool(self.last_seen)


def build(
    contents: InboxContents, now: float, day_start: float, acknowledged: frozenset[str] = frozenset()
) -> Snapshot:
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
        acknowledged=acknowledged,
    )


def read(inbox: Inbox, clock: Clock, acknowledged: frozenset[str] = frozenset()) -> Snapshot:
    """Read the inbox and build the snapshot."""
    now = clock.now()
    return build(inbox.read(), now, clock.day_start(now), acknowledged)
