"""In-memory fakes of the ports, for the application and adapter tests."""

from __future__ import annotations

from collections.abc import Callable

from claude_monitor.application.ports import InboxContents
from claude_monitor.domain.readings import Reading
from tests.factories import NOW


class FakeClock:
    def __init__(self, now: float = NOW):
        self.time = now

    def now(self) -> float:
        return self.time

    def day_start(self, now: float) -> float:
        return now - 12 * 3600


class FakeInbox:
    def __init__(self, *readings: Reading, configured: bool = True):
        self.readings = list(readings)
        self.configured = configured
        self.reads = 0
        self.error: Exception | None = None

    def read(self) -> InboxContents:
        self.reads += 1
        if self.error is not None:
            raise self.error
        return InboxContents(tuple(self.readings), self.configured, "fake-inbox")


class ManualScheduler:
    def __init__(self):
        self.intervals: dict[str, tuple[float, Callable[[], None]]] = {}
        self.cleared: list[str] = []

    def set_interval(self, key: str, delay_ms: float, callback: Callable[[], None]) -> None:
        self.intervals[key] = (delay_ms, callback)

    def clear_interval(self, key: str) -> None:
        self.intervals.pop(key, None)
        self.cleared.append(key)

    def tick(self) -> None:
        for _, callback in list(self.intervals.values()):
            callback()


class ListLog:
    def __init__(self):
        self.lines: list[tuple[str, str]] = []

    def info(self, message: str) -> None:
        self.lines.append(("info", message))

    def warning(self, message: str) -> None:
        self.lines.append(("warning", message))

    def error(self, message: str) -> None:
        self.lines.append(("error", message))


class HeldJobs:
    """A task runner that keeps jobs until `run()`; `run_now` runs them at once."""

    def __init__(self):
        self.jobs: list[Callable[[], None]] = []

    def __call__(self, job: Callable[[], None]) -> None:
        self.jobs.append(job)

    def run(self) -> None:
        while self.jobs:
            self.jobs.pop(0)()


def run_now(job: Callable[[], None]) -> None:
    job()
