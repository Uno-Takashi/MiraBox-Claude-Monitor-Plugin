"""The simulator's scenarios (adapters.simulator.scenarios)."""

import pytest

from claude_monitor.adapters.simulator.scenarios import SCENARIOS, FixedClock, SimulatedInbox
from claude_monitor.application import snapshot
from claude_monitor.domain.readings import FIVE_HOUR

CLOCK = FixedClock()


def snap(name):
    return snapshot.read(SimulatedInbox(name, CLOCK), CLOCK)


@pytest.mark.parametrize("name", list(SCENARIOS))
def test_every_scenario_reads(name):
    s = snap(name)
    assert s.location == "simulator" and s.configured == (name != "not-configured")


def test_what_the_scenarios_show():
    assert snap("normal").windows[FIVE_HOUR].window.percent == 42 and snap("normal").sessions.busy == 2
    assert snap("near-limit").windows[FIVE_HOUR].window.percent == 87
    assert snap("limit").windows[FIVE_HOUR].window.percent == 100
    assert snap("waiting").unanswered and not snap("normal").unanswered
    assert snap("stale").windows[FIVE_HOUR].stale(CLOCK.now())
    assert not snap("empty").has_readings


def test_unknown_scenario_and_the_fixed_clock():
    with pytest.raises(KeyError):
        SimulatedInbox("nope", CLOCK)
    assert CLOCK.day_start(CLOCK.now()) == CLOCK.now() - 12 * 3600
