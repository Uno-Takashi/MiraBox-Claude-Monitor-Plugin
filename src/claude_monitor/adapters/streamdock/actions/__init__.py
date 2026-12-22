"""The controllers, by the last part of their manifest UUID."""

from __future__ import annotations

from collections.abc import Callable

from ....application.monitor import UsageMonitor
from .base import MonitorAction
from .sessions import SessionsKey
from .usage import UsageKey, UsageKnob

ACTIONS: dict[str, type[MonitorAction]] = {"usage": UsageKnob, "usagekey": UsageKey, "sessions": SessionsKey}

ActionFactory = Callable[[str, str, dict, object], "MonitorAction | None"]


def action_factory(monitor: UsageMonitor) -> ActionFactory:
    """`create_action(uuid, context, settings, plugin)` for the plugin runtime, with `monitor` injected."""

    def create_action(uuid: str, context: str, settings: dict, plugin) -> MonitorAction | None:
        cls = ACTIONS.get(uuid.rsplit(".", 1)[-1])
        return cls(uuid, context, settings, plugin, monitor) if cls else None

    return create_action
