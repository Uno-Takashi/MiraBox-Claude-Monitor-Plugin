"""Small builders for readings, shared by the tests of every layer. Every value here is made up."""

from __future__ import annotations

from claude_monitor.domain.readings import FIVE_HOUR, MOD, SEVEN_DAY, STATUS_LINE, RateWindow, Reading, SessionState

NOW = 1_800_000_000.0


def window(kind: str = FIVE_HOUR, percent: float = 42.0, left: float | None = 9000.0, now: float = NOW) -> RateWindow:
    return RateWindow(kind, percent, None if left is None else now + left)


def reading(
    session: str = "s1",
    source: str = STATUS_LINE,
    at: float = NOW - 5,
    windows: tuple[RateWindow, ...] | None = None,
    **changes,
) -> Reading:
    if windows is None:
        windows = (window(FIVE_HOUR, 42.0), window(SEVEN_DAY, 63.0, left=3 * 86400))
    return Reading(source=source, session_id=session, environment="linux", captured_at=at, windows=windows, **changes)


def mod_reading(session: str = "m1", status: str = "busy", at: float = NOW - 5, **changes) -> Reading:
    since = changes.pop("since", at - 10)
    waiting_for = changes.pop("waiting_for", None)
    state = changes.pop("state") if "state" in changes else SessionState(status, waiting_for, since)
    return reading(session, MOD, at, changes.pop("windows", ()), state=state, **changes)


def status_line_json(session: str = "abc-123", five: float = 42.0, week: float = 63.0, now: float = NOW) -> dict:
    """A status line input as Claude Code documents it (https://code.claude.com/docs/en/statusline)."""
    return {
        "hook_event_name": "Status",
        "session_id": session,
        "transcript_path": "/home/someone/.claude/projects/x/abc-123.jsonl",
        "cwd": "/home/someone/project",
        "model": {"id": "claude-opus-x", "display_name": "Opus"},
        "workspace": {"current_dir": "/home/someone/project", "project_dir": "/home/someone/project"},
        "version": "2.1.400",
        "cost": {"total_cost_usd": 1.25, "total_duration_ms": 1000, "total_lines_added": 3},
        "context_window": {"used_percentage": 23.5, "context_window_size": 200000},
        "rate_limits": {
            "five_hour": {"used_percentage": five, "resets_at": now + 9000},
            "seven_day": {"used_percentage": week, "resets_at": now + 3 * 86400},
        },
    }


def mod_json(session: str = "m-1", status: str = "busy", now: float = NOW, **changes) -> dict:
    """A record of the companion mod, format 1 (companion/hooks/register.js)."""
    record = {
        "format": 1,
        "source": "mod",
        "session_id": session,
        "environment": "windows",
        "surface": "vscode",
        "captured_at": now * 1000,
        "model": "Opus",
        "rate_limits": [
            {"kind": "five_hour", "percent": 23.5, "resets_at": now + 3600},
            {"kind": "seven_day", "percent": 41.2, "resets_at": now + 86400},
        ],
        "cost_usd": 0.5,
        "context_percent": 12,
        "state": {"status": status, "waiting_for": None, "since": (now - 30) * 1000},
        "ended": False,
    }
    record.update(changes)
    return record
