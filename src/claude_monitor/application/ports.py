"""The ports: what the application needs from the outside, as protocols the adapters implement."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Protocol

from ..domain.readings import Reading


@dataclass(frozen=True)
class InboxContents:
    """What the inbox holds now."""

    readings: tuple[Reading, ...] = ()
    configured: bool = True  # False: the inbox folder does not exist (no bridge has written yet)
    location: str = ""  # where the readings come from, for the property inspector and the command line


class Inbox(Protocol):
    """The readings the bridges left (the status line bridge and the companion mod). Reads only."""

    def read(self) -> InboxContents: ...


class Clock(Protocol):
    def now(self) -> float:
        """Unix time in seconds."""

    def day_start(self, now: float) -> float:
        """Unix time of the local midnight that began the day of `now`."""


class Scheduler(Protocol):
    """Repeating callbacks (the plugin's timer)."""

    def set_interval(self, key: str, delay_ms: float, callback: Callable[[], None]) -> None: ...

    def clear_interval(self, key: str) -> None: ...


class Log(Protocol):
    def info(self, message: str) -> None: ...

    def warning(self, message: str) -> None: ...

    def error(self, message: str) -> None: ...


class NullLog:
    """A Log that drops everything."""

    def info(self, message: str) -> None:
        pass

    def warning(self, message: str) -> None:
        pass

    def error(self, message: str) -> None:
        pass


TaskRunner = Callable[[Callable[[], None]], None]  # runs a job off the caller's thread (or right away, in tests)
