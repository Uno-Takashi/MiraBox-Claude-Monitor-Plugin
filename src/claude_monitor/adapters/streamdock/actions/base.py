"""What every action shares: following the monitor, drawing the picture, the property inspector's status request."""

from __future__ import annotations

import threading

from ....application.monitor import UsageMonitor
from ....application.snapshot import Snapshot
from ...render import data_url
from .. import presenter
from ..runtime.action import Action


class MonitorAction(Action):
    """A controller for one placed action: Stream Dock events in, monitor calls out, pictures back.

    Subclasses draw (`picture_url`) and handle their gestures.
    """

    def __init__(self, action: str, context: str, settings: dict, plugin, monitor: UsageMonitor):
        super().__init__(action, context, settings, plugin)
        self.monitor = monitor
        self.following = False
        self._image: str | None = None
        self._show_lock = threading.Lock()  # snapshots arrive on the poller's thread and on event threads

    def picture_url(self, snap: Snapshot) -> str:  # pragma: no cover - overridden
        raise NotImplementedError

    def on_appeared(self) -> None:
        self.set_title("")  # the picture carries everything
        self.following = True
        self.monitor.subscribe(self.context, self.show, self.plugin.timer)

    def _leave(self) -> None:
        if self.following:
            self.monitor.unsubscribe(self.context)
            self.following = False

    def on_will_disappear(self) -> None:
        self._leave()

    def on_delete_action(self, data: dict) -> None:
        self._leave()

    def on_did_receive_settings(self, settings: dict) -> None:
        super().on_did_receive_settings(settings)
        self.redraw()

    def on_send_to_plugin(self, payload: dict) -> None:
        """{"request": "status"} -> {"status": {inbox, configured, statusline, mod, sessions}}"""
        if payload.get("request") == "status":
            self.send_to_property_inspector({"status": presenter.status(self.monitor.snapshot())})

    def save(self, **changes: str) -> None:
        """Keep a setting the gesture changed (the meter shown), so it survives a restart."""
        self.set_settings({**self.settings, **changes})

    def redraw(self) -> None:
        self.show(self.monitor.snapshot())

    def show(self, snap: Snapshot) -> None:
        """Draw and send the picture, one at a time, skipping a picture identical to the last one sent."""
        with self._show_lock:
            url = self.picture_url(snap)
            if url != self._image:
                self.set_image(url)
                self._image = url


def usage_url(draw, snap: Snapshot, settings: dict) -> str:
    return data_url(draw(presenter.usage_picture(snap, settings)))
