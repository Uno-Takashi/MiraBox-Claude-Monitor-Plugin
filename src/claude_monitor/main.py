"""The composition root of the MiraBox Stream Dock plugin: wires the concrete adapters into the application.

Stream Dock starts the plugin as:

ClaudeMonitor.exe -port <port> -pluginUUID <uuid> -registerEvent <event> -info <json>

The plugin reads the inbox the status line bridge and the companion mod write (`adapters.system.paths`), or a
simulated one when CLAUDE_MONITOR_SIMULATOR names a scenario (`sources`); with a value that is neither a scenario nor
off, the plugin logs it and does not start. It makes no network requests other than its WebSocket to Stream Dock.
"""

from __future__ import annotations

import argparse
import time
from collections.abc import Sequence

from .adapters.streamdock.actions import action_factory
from .adapters.streamdock.runtime.logger import Logger
from .adapters.streamdock.runtime.plugin import Plugin
from .adapters.system.clock import SystemClock
from .application.monitor import UsageMonitor, start_thread
from .application.ports import Inbox
from .sources import SimulatorSetting, default_inbox


def build_plugin(
    port: int, plugin_uuid: str, register_event: str, inbox: Inbox | None = None, connect: bool = True
) -> Plugin:
    """The plugin with everything wired: inbox -> monitor -> controllers -> runtime."""
    clock = SystemClock()
    monitor = UsageMonitor(inbox or default_inbox(clock), clock, run_in_background=start_thread, log=Logger)
    return Plugin(port, plugin_uuid, register_event, action_factory(monitor), connect=connect)


def parse_args(argv: Sequence[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Claude Monitor (Unofficial) for MiraBox Stream Dock")
    parser.add_argument("-port", type=int, required=True, help="Stream Dock's WebSocket port")
    parser.add_argument("-pluginUUID", required=True, help="the plugin's id for this session")
    parser.add_argument("-registerEvent", required=True, help="the event that registers the plugin")
    parser.add_argument("-info", required=True, help="Stream Dock and device information (JSON)")
    return parser.parse_args(argv)


def main(argv: Sequence[str] | None = None, startup_delay: float = 1.0) -> None:
    args = parse_args(argv)
    Logger.info("plugin start")
    time.sleep(startup_delay)  # as the SDK does: give Stream Dock a moment before connecting
    try:
        plugin = build_plugin(args.port, args.pluginUUID, args.registerEvent)
    except SimulatorSetting as e:
        Logger.error(f"not starting: {e}")
        raise SystemExit(2) from e
    plugin.stopped.wait()  # set by the runtime however the connection ends, even before this line runs
    Logger.info("plugin stopped")
