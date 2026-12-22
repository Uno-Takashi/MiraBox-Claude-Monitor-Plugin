"""The shared monitor: one poller reads the inbox for every key and knob, and hands each the same `Snapshot`.

Reading the inbox is a cheap local job (a folder listing and the files that changed), done every
`UsageMonitor.poll_interval` seconds while at least one control is on screen, off the caller's thread. Every poll
publishes a fresh snapshot, because the time until a window resets and the age of a reading move on even when no
file changed; the controls skip pictures that did not change. A subscriber that raises is logged and skipped: it
never stops the polling. A failing read is logged once per distinct message and the last snapshot stays.
"""

from __future__ import annotations

import threading
from collections.abc import Callable
from dataclasses import replace

from . import snapshot
from .ports import Clock, Inbox, Log, NullLog, Scheduler, TaskRunner
from .snapshot import Snapshot

POLL_KEY = "claude-monitor-inbox"


def start_thread(job: Callable[[], None]) -> None:
    """The default task runner: a daemon thread per job."""
    threading.Thread(target=job, daemon=True).start()


class UsageMonitor:
    poll_interval = 2.0  # seconds

    def __init__(
        self, inbox: Inbox, clock: Clock, run_in_background: TaskRunner = start_thread, log: Log | None = None
    ):
        self.inbox = inbox
        self.clock = clock
        self._run = run_in_background
        self._log = log or NullLog()
        self._lock = threading.Lock()
        self._subscribers: dict[str, Callable[[Snapshot], None]] = {}
        self._scheduler: Scheduler | None = None
        self._snapshot = Snapshot()
        self._busy = False
        self._acknowledged: frozenset[str] = frozenset()
        self._last_logged: str | None = None

    @property
    def subscribers(self) -> tuple[str, ...]:
        with self._lock:
            return tuple(self._subscribers)

    def snapshot(self) -> Snapshot:
        with self._lock:
            return self._snapshot

    def subscribe(self, key: str, callback: Callable[[Snapshot], None], scheduler: Scheduler) -> None:
        """Get every new snapshot; the first subscriber starts the polling on `scheduler`."""
        with self._lock:
            first = not self._subscribers
            self._subscribers[key] = callback
            current = self._snapshot
        if first:
            self._scheduler = scheduler
            scheduler.set_interval(POLL_KEY, self.poll_interval * 1000, self.refresh)
        self._show(key, callback, current)
        if first:
            self.refresh()

    def unsubscribe(self, key: str) -> None:
        with self._lock:
            had = self._subscribers.pop(key, None) is not None
            scheduler = self._scheduler if had and not self._subscribers else None
            if scheduler is not None:
                self._scheduler = None
        if scheduler is not None:  # the last one left: stop polling
            scheduler.clear_interval(POLL_KEY)

    def refresh(self) -> None:
        """Read the inbox in the background and publish the result (skipped while a read is under way)."""
        with self._lock:
            if self._busy:
                return
            self._busy = True

        def job() -> None:
            try:
                with self._lock:
                    acknowledged = self._acknowledged
                fresh = snapshot.read(self.inbox, self.clock, acknowledged)
                self._last_logged = None
                self._set(fresh)  # before the next read may start, so an older snapshot never follows a newer one
            except Exception as e:  # a broken inbox must not stop the polling: keep the last snapshot
                self._log_once(f"cannot read the inbox: {e!r}")
            finally:
                with self._lock:
                    self._busy = False

        self._run(job)

    def acknowledge(self) -> None:
        """The person saw the sessions that wait now: stop highlighting these waits (another one shows again)."""
        with self._lock:
            waits = self._snapshot.sessions.waiting_keys
            self._acknowledged = (self._acknowledged | waits) if len(self._acknowledged) < 1000 else waits
            current = replace(self._snapshot, acknowledged=self._acknowledged)
        self._set(current)

    def _set(self, fresh: Snapshot) -> None:
        with self._lock:
            if fresh.acknowledged != self._acknowledged:
                fresh = replace(fresh, acknowledged=self._acknowledged)  # a read that began before a press
            self._snapshot = fresh
            callbacks = list(self._subscribers.items())
        for key, callback in callbacks:
            self._show(key, callback, fresh)

    def _show(self, key: str, callback: Callable[[Snapshot], None], current: Snapshot) -> None:
        try:
            callback(current)
        except Exception as e:  # one control that cannot be drawn must not stop the others or the poller
            try:
                self._log.error(f"showing {key}: {e!r}")
            except Exception:  # nor a log that fails
                pass

    def _log_once(self, message: str) -> None:
        if message != self._last_logged:
            self._log.warning(message)
            self._last_logged = message
