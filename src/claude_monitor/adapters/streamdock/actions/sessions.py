"""The sessions key: the Claude Code sessions the companion mod reports, idle, working or waiting for you.

UUID: com.unotakashi.claudemonitor.sessions (Keypad)
settings: {"theme": "mono" | "status" | "accent"}

Press: acknowledge the sessions that wait now; their highlight (here and on the usage controls) stops until another
session starts waiting.
"""

from __future__ import annotations

from ....application.snapshot import Snapshot
from ...render import data_url, draw_sessions_key
from .. import presenter
from .base import MonitorAction


class SessionsKey(MonitorAction):
    def picture_url(self, snap: Snapshot) -> str:
        return data_url(draw_sessions_key(presenter.sessions_picture(snap, self.settings)))

    def on_key_up(self, payload: dict) -> None:
        self.monitor.acknowledge()
