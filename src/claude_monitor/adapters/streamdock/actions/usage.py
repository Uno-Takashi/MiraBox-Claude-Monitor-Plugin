"""The usage knob and key: one meter at a time (5-hour window, weekly window, context, today's estimated cost).

UUIDs: com.unotakashi.claudemonitor.usage (Knob), com.unotakashi.claudemonitor.usagekey (Keypad)
settings: {"meter": "five_hour" | "seven_day" | "context" | "today", "threshold": "50" .. "90" (default "80"),
           "theme": "mono" | "status" | "accent"}

Knob: turn for the next or previous meter (stopping at the first and the last), press (or tap the screen above it)
to read the inbox again. Key: press for the next meter, back to the first after the last. The meter shown is saved
in the settings.
"""

from __future__ import annotations

from ....application.snapshot import Snapshot
from ....domain import meters
from ...render import draw_key, draw_knob
from .base import MonitorAction, usage_url


class UsageKnob(MonitorAction):
    def picture_url(self, snap: Snapshot) -> str:
        return usage_url(draw_knob, snap, self.settings)

    def on_dial_rotate(self, payload: dict) -> None:
        ticks = int(payload.get("ticks") or 0)
        current = meters.parse_meter(self.settings.get("meter"))
        target = meters.turned(current, ticks)
        if target != current:
            self.save(meter=target)
            self.redraw()

    def on_dial_up(self, payload: dict) -> None:  # pressed and released
        self.monitor.refresh()

    def on_touch_tap(self, payload: dict) -> None:
        self.monitor.refresh()


class UsageKey(MonitorAction):
    def picture_url(self, snap: Snapshot) -> str:
        return usage_url(draw_key, snap, self.settings)

    def on_key_up(self, payload: dict) -> None:
        settings = payload.get("settings")
        if isinstance(settings, dict):
            self.settings = settings
        self.save(meter=meters.following(meters.parse_meter(self.settings.get("meter"))))
        self.redraw()
