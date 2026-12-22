"""The meters a knob or key steps through, and the settings that choose them.

- `five_hour`: the plan's 5-hour session window (share used, time until it resets)
- `seven_day`: the plan's weekly window
- `context`: how full the context window of the session used last is
- `today`: the estimated cost of the sessions read since local midnight

A knob stops at the first and the last meter; a key wraps around, like a device button.
"""

from __future__ import annotations

from .readings import FIVE_HOUR, SEVEN_DAY

CONTEXT = "context"
TODAY = "today"
METERS = (FIVE_HOUR, SEVEN_DAY, CONTEXT, TODAY)
DEFAULT_METER = FIVE_HOUR
LABELS = {FIVE_HOUR: "5-HOUR", SEVEN_DAY: "WEEKLY", CONTEXT: "CONTEXT", TODAY: "TODAY"}
SHORT = {FIVE_HOUR: "5H", SEVEN_DAY: "WEEK"}  # the other window, in a detail line ("WEEK 63%")

THRESHOLDS = (50, 60, 70, 80, 90)  # percent from which a window shows "near the limit"
DEFAULT_THRESHOLD = 80

THEMES = ("mono", "status", "accent")
DEFAULT_THEME = "mono"


def parse_meter(value: object) -> str:
    return value if isinstance(value, str) and value in METERS else DEFAULT_METER


def turned(meter: str, ticks: int) -> str:
    """The meter `ticks` steps away (positive: clockwise), stopping at the ends."""
    i = METERS.index(parse_meter(meter)) + ticks
    return METERS[min(len(METERS) - 1, max(0, i))]


def following(meter: str) -> str:
    """The next meter, back to the first after the last."""
    return METERS[(METERS.index(parse_meter(meter)) + 1) % len(METERS)]


def parse_threshold(value: object) -> int:
    try:
        n = int(str(value))
    except ValueError:
        return DEFAULT_THRESHOLD
    return n if n in THRESHOLDS else DEFAULT_THRESHOLD


def parse_theme(value: object) -> str:
    return value if isinstance(value, str) and value in THEMES else DEFAULT_THEME


def other_window(meter: str) -> str | None:
    """The window a detail line shows beside a window meter (the weekly beside the 5-hour, and the reverse)."""
    return {FIVE_HOUR: SEVEN_DAY, SEVEN_DAY: FIVE_HOUR}.get(meter)
