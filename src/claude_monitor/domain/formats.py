"""The two inbox formats, parsed from already-decoded JSON into `Reading`s. Only the listed fields are read; anything
else in the data (paths, names, repository details) is ignored. A value of the wrong type is treated as missing.

Status line file `statusline/<environment>--<session id>.json`: Claude Code's status line input as the bridge
received it (https://code.claude.com/docs/en/statusline). Fields read:

    session_id                                   string
    model.display_name (else model.id)           string
    cost.total_cost_usd                          number
    context_window.used_percentage               number or null
    rate_limits.<kind>.used_percentage           number, 0 to 100
    rate_limits.<kind>.resets_at                 number, Unix seconds

Mod file `mod/<session id>.json`, written by the companion mod (companion/hooks/register.js), format 1:

    {"format": 1, "source": "mod", "session_id": str, "environment": str, "captured_at": Unix ms (written),
     "measured_at": Unix ms | null (the last session.measure),   (times on the mod's clock, see parse_mod)
     "model": str | null, "rate_limits": [{"kind": str, "percent": number, "resets_at": Unix s | null}],
     "cost_usd": number | null, "context_percent": number | null,
     "state": {"status": "busy" | "waiting" | "idle", "waiting_for": str | null, "since": Unix ms | null} | null,
     "ended": bool}
"""

from __future__ import annotations

import math
import re

from .readings import MOD, STATUS_LINE, STATUSES, RateWindow, Reading, SessionState

MOD_FORMAT = 1
_ID = re.compile(r"[A-Za-z0-9_.-]{1,100}")
_ENVIRONMENT = re.compile(r"[A-Za-z0-9_.-]{1,40}")
_KIND = re.compile(r"[a-z0-9_]{1,40}")
_SEPARATOR = "--"


def _number(value: object, low: float = -math.inf, high: float = math.inf) -> float | None:
    if isinstance(value, bool) or not isinstance(value, int | float):
        return None
    if not math.isfinite(value):
        return None
    return float(min(high, max(low, value)))


def _text(value: object, limit: int = 80) -> str | None:
    if not isinstance(value, str):
        return None
    cleaned = "".join(ch for ch in value if ch.isprintable()).strip()
    return cleaned[:limit] or None


def _dict(value: object) -> dict:
    return value if isinstance(value, dict) else {}


def split_name(stem: str) -> tuple[str, str]:
    """(environment, session id) from a status line file name `<environment>--<session id>` (without .json)."""
    environment, sep, session = stem.partition(_SEPARATOR)
    if not sep:
        environment, session = "unknown", stem
    if not _ENVIRONMENT.fullmatch(environment):
        environment = "unknown"
    return environment, session


def parse_status_line(data: object, stem: str, modified: float) -> Reading | None:
    """A status line file's reading, or None when it is not a status line input. Both times are the file's
    modification time; the inbox keeps the earlier `captured_at` when the figures did not change."""
    if not isinstance(data, dict):
        return None
    environment, name_session = split_name(stem)
    session = data.get("session_id")
    session_id = session if isinstance(session, str) and _ID.fullmatch(session) else name_session
    if not _ID.fullmatch(session_id):
        return None
    model = _dict(data.get("model"))
    windows = []
    for kind, value in _dict(data.get("rate_limits")).items():
        w = _dict(value)
        percent = _number(w.get("used_percentage"), 0, 1000)
        if not isinstance(kind, str) or not _KIND.fullmatch(kind) or percent is None:
            continue
        windows.append(RateWindow(kind, percent, _number(w.get("resets_at"), 0)))
    return Reading(
        source=STATUS_LINE,
        session_id=session_id,
        environment=environment,
        captured_at=modified,
        windows=tuple(sorted(windows, key=lambda w: w.kind)),
        cost_usd=_number(_dict(data.get("cost")).get("total_cost_usd"), 0),
        context_percent=_number(_dict(data.get("context_window")).get("used_percentage"), 0, 100),
        model=_text(model.get("display_name")) or _text(model.get("id")),
        updated_at=modified,
    )


def parse_mod(data: object, modified: float) -> Reading | None:
    """A mod file's reading, or None when it is not format 1 of the companion mod. `modified` is the file's
    modification time: the write time, and the anchor that moves the record's own times onto the reader's clock."""
    if not isinstance(data, dict) or data.get("format") != MOD_FORMAT or data.get("source") != MOD:
        return None
    session_id = data.get("session_id")
    if not isinstance(session_id, str) or not _ID.fullmatch(session_id):
        return None
    environment = data.get("environment")
    if not isinstance(environment, str) or not _ENVIRONMENT.fullmatch(environment):
        environment = "unknown"
    # The record's times come from the clock of the machine Claude Code runs on (WSL may drift from Windows). The
    # file's modification time is when it was written, on the reader's clock: every time is moved by the difference.
    written_ms = _number(data.get("captured_at"), 0)
    measured_ms = _number(data.get("measured_at"), 0)
    offset = 0.0 if written_ms is None else modified - written_ms / 1000
    windows = []
    limits = data.get("rate_limits")
    for item in limits if isinstance(limits, list) else []:
        w = _dict(item)
        kind, percent = w.get("kind"), _number(w.get("percent"), 0, 1000)
        if not isinstance(kind, str) or not _KIND.fullmatch(kind) or percent is None:
            continue
        windows.append(RateWindow(kind, percent, _number(w.get("resets_at"), 0)))
    state = None
    raw_state = _dict(data.get("state"))
    if raw_state.get("status") in STATUSES:
        since_ms = _number(raw_state.get("since"), 0)
        state = SessionState(
            status=raw_state["status"],
            waiting_for=_text(raw_state.get("waiting_for"), 40),
            since=None if since_ms is None else since_ms / 1000 + offset,
            key=f"{session_id}@{since_ms}",
        )
    return Reading(
        source=MOD,
        session_id=session_id,
        environment=environment,
        captured_at=modified if measured_ms is None else measured_ms / 1000 + offset,
        windows=tuple(sorted(windows, key=lambda w: w.kind)),
        cost_usd=_number(data.get("cost_usd"), 0),
        context_percent=_number(data.get("context_percent"), 0, 100),
        model=_text(data.get("model")),
        state=state,
        ended=data.get("ended") is True,
        updated_at=modified,
    )
