"""Choosing where readings come from (a composition helper for the plugin and the command line).

`CLAUDE_MONITOR_SIMULATOR` unset, empty, `0` or `off`: the real inbox (`adapters.system.paths.plugin_inbox`, or
`CLAUDE_MONITOR_INBOX`). `1`: the `normal` scenario. A scenario name (`adapters.simulator.scenarios`): that scenario.
Anything else is refused, so a typo never silently shows real data as a demonstration or the reverse.
"""

from __future__ import annotations

import os
from collections.abc import Mapping
from pathlib import Path

from .adapters.inbox.files import FileInbox
from .adapters.simulator.scenarios import SCENARIOS, SimulatedInbox
from .adapters.system.paths import plugin_inbox
from .application.ports import Clock, Inbox

SIMULATOR_VARIABLE = "CLAUDE_MONITOR_SIMULATOR"
OFF = ("", "0", "off", "false", "no")


class SimulatorSetting(Exception):
    """CLAUDE_MONITOR_SIMULATOR has a value that is neither off nor a scenario."""


def scenario_from(env: Mapping[str, str]) -> str | None:
    value = env.get(SIMULATOR_VARIABLE, "").strip().lower()
    if value in OFF:
        return None
    if value == "1":
        return "normal"
    if value in SCENARIOS:
        return value
    raise SimulatorSetting(f"{SIMULATOR_VARIABLE}={value!r} is not one of: off, 1, {', '.join(SCENARIOS)}")


def default_inbox(clock: Clock, env: Mapping[str, str] | None = None, root: Path | None = None) -> Inbox:
    env = os.environ if env is None else env
    scenario = scenario_from(env)
    if scenario is not None:
        return SimulatedInbox(scenario, clock)
    return FileInbox(root if root is not None else plugin_inbox(env=env))
