"""The presenter: turns the application's `Snapshot` and an action's settings into plain picture view models.

States (docs/design.md): normal, near the limit, limit reached (with the time until the reset), another meter, a
meter without a window (today's estimated cost), a session waiting for the person, old readings (dimmed, with their
age), no data yet, and not set up (no bridge has written anything).
"""

from __future__ import annotations

from ...application.snapshot import Snapshot
from ...domain import meters, text
from ...domain.readings import FIVE_HOUR, SEVEN_DAY
from ...domain.usage import LIMIT, NEAR, STALE_AFTER, level
from ..render import SessionsPicture, UsagePicture


def _waiting(snap: Snapshot) -> str:
    return f"{snap.sessions.waiting} WAITING"


def _not_set_up(snap: Snapshot) -> bool:
    return not snap.configured and not snap.has_readings


def _no_data(label: str, snap: Snapshot, detail: str, theme: str, bar: float | None = 0.0) -> UsagePicture:
    attention = snap.unanswered
    caption = _waiting(snap) if attention else "NO DATA"
    return UsagePicture(
        label, "--", caption, detail, bar=bar, tone="faded", dim_value=True, attention=attention, theme=theme
    )


def _caption(snap: Snapshot, captured_at: float, tone: str, normal: str) -> tuple[str, bool, bool]:
    """(caption, stale, attention) for a reading made at `captured_at`."""
    if snap.unanswered:
        return _waiting(snap), snap.now - captured_at > STALE_AFTER, True
    if snap.now - captured_at > STALE_AFTER:
        return text.age(snap.now - captured_at), True, False
    return {LIMIT: "LIMIT", NEAR: "NEAR LIMIT"}.get(tone, normal), False, False


def usage_picture(snap: Snapshot, settings: dict) -> UsagePicture:
    meter = meters.parse_meter(settings.get("meter"))
    threshold = meters.parse_threshold(settings.get("threshold"))
    theme = meters.parse_theme(settings.get("theme"))
    label = meters.LABELS[meter]
    if _not_set_up(snap):
        return UsagePicture(label, "--", "SET UP", tone="setup", dim_value=True, theme=theme)
    if meter in (FIVE_HOUR, SEVEN_DAY):
        other = meters.other_window(meter)
        seen_other = snap.windows.get(other) if other else None
        detail = f"{meters.SHORT[other]} {text.percent(seen_other.window.percent)}" if other and seen_other else ""
        seen = snap.windows.get(meter)
        if seen is None:
            return _no_data(label, snap, detail, theme)
        w = seen.window
        tone = level(w.percent, threshold)
        caption, stale, attention = _caption(snap, seen.captured_at, tone, "USED")
        left = w.seconds_left(snap.now)
        return UsagePicture(
            label=label,
            value=text.percent(w.percent),
            caption=caption,
            detail=detail,
            reset="" if left is None else text.duration(left),
            bar=min(1.0, w.percent / 100),
            pace=w.elapsed(snap.now),
            tone="faded" if stale else tone,
            dim_value=stale,
            attention=attention,
            theme=theme,
        )
    if meter == meters.CONTEXT:
        r = snap.context
        model = (r.model or "").upper()[:14] if r else ""
        if r is None or r.context_percent is None:
            return _no_data(label, snap, "", theme)
        tone = level(r.context_percent, threshold)
        caption, stale, attention = _caption(snap, r.captured_at, tone, "USED")
        return UsagePicture(
            label=label,
            value=text.percent(r.context_percent),
            caption=caption,
            detail=model,
            bar=min(1.0, r.context_percent / 100),
            tone="faded" if stale else tone,
            dim_value=stale,
            attention=attention,
            theme=theme,
        )
    today = snap.today  # meters.TODAY
    sessions = f"{today.sessions} SESSION" + ("" if today.sessions == 1 else "S")
    if today.cost_usd is None:
        return _no_data(label, snap, sessions if today.sessions else "", theme, bar=None)
    attention = snap.unanswered
    return UsagePicture(
        label=label,
        value=text.money(today.cost_usd),
        caption=_waiting(snap) if attention else "EST. COST",
        detail=sessions,
        attention=attention,
        theme=theme,
    )


def sessions_picture(snap: Snapshot, settings: dict) -> SessionsPicture:
    theme = meters.parse_theme(settings.get("theme"))
    s = snap.sessions
    if _not_set_up(snap):
        return SessionsPicture("off", "SET UP", theme=theme)
    if snap.unanswered:
        return SessionsPicture("waiting", _waiting(snap), attention=True, theme=theme)
    if s.total == 0:
        return SessionsPicture("off", "NO SESSIONS" if "mod" in snap.last_seen else "NO DATA", theme=theme)
    state = "busy" if s.busy else "idle"
    if s.waiting:  # waits the person has acknowledged
        return SessionsPicture(state, _waiting(snap), theme=theme)
    return SessionsPicture(state, f"{s.busy} BUSY" if s.busy else f"{s.idle} IDLE", theme=theme)


def status(snap: Snapshot) -> dict:
    """What the property inspector shows about the bridges: where the inbox is and how fresh each source is."""

    def seen(source: str) -> str | None:
        at = snap.last_seen.get(source)
        return None if at is None else ("just now" if snap.now - at < 60 else text.age(snap.now - at).lower())

    s = snap.sessions
    return {
        "inbox": snap.location,
        "configured": snap.configured,
        "statusline": seen("statusline"),
        "mod": seen("mod"),
        "sessions": {"busy": s.busy, "waiting": s.waiting, "idle": s.idle},
    }
