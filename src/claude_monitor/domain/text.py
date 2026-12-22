"""Short texts for the small screens: durations, ages, money, tokens. ASCII only (Pillow's built-in font lacks some
glyphs)."""

from __future__ import annotations

import math

MINUTE = 60
HOUR = 3600
DAY = 86400


def duration(seconds: float) -> str:
    """Time left: "<1m", "38m", "2h 41m", "3d 4h" (rounded down)."""
    s = max(0, int(seconds))
    if s < MINUTE:
        return "<1m"
    if s < HOUR:
        return f"{s // MINUTE}m"
    if s < DAY:
        return f"{s // HOUR}h {s % HOUR // MINUTE}m"
    return f"{s // DAY}d {s % DAY // HOUR}h"


def age(seconds: float) -> str:
    """How old a reading is: "1 MIN AGO", "25 MIN AGO", "3 H AGO", "2 D AGO"."""
    s = max(0, int(seconds))
    if s < HOUR:
        return f"{max(1, s // MINUTE)} MIN AGO"
    if s < DAY:
        return f"{s // HOUR} H AGO"
    return f"{s // DAY} D AGO"


def money(usd: float) -> str:
    """An estimate in US dollars: "~$0.42", "~$4.80", "~$123"."""
    if usd < 100:
        return f"~${usd:.2f}"
    return f"~${math.floor(usd)}"


def percent(value: float) -> str:
    """A share as a whole percent, rounded down: "42%"."""
    return f"{max(0, math.floor(value))}%"
