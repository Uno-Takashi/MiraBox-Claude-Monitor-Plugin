"""The composition roots: choosing the inbox (sources) and wiring the plugin (main)."""

import pytest

from claude_monitor import main as main_module
from claude_monitor import sources
from claude_monitor.adapters.inbox.files import FileInbox
from claude_monitor.adapters.simulator.scenarios import SimulatedInbox
from tests.application.fakes import FakeClock, FakeInbox


@pytest.mark.parametrize("value", ["", "0", "off", "OFF", "false", "no"])
def test_the_real_inbox_unless_a_scenario_is_named(value, tmp_path):
    inbox = sources.default_inbox(FakeClock(), {"CLAUDE_MONITOR_SIMULATOR": value}, root=tmp_path)
    assert isinstance(inbox, FileInbox) and inbox.root == tmp_path


def test_the_inbox_variable_is_used(tmp_path):
    inbox = sources.default_inbox(FakeClock(), {"CLAUDE_MONITOR_INBOX": str(tmp_path)})
    assert isinstance(inbox, FileInbox) and inbox.root == tmp_path
    assert isinstance(sources.default_inbox(FakeClock()), (FileInbox, SimulatedInbox))


def test_scenarios_and_typos():
    assert sources.default_inbox(FakeClock(), {"CLAUDE_MONITOR_SIMULATOR": "1"}).scenario == "normal"
    assert sources.default_inbox(FakeClock(), {"CLAUDE_MONITOR_SIMULATOR": " Limit "}).scenario == "limit"
    with pytest.raises(sources.SimulatorSetting):
        sources.scenario_from({"CLAUDE_MONITOR_SIMULATOR": "lmit"})


def test_build_plugin_wires_everything():
    plugin = main_module.build_plugin(1, "uuid", "registerPlugin", inbox=FakeInbox(), connect=False)
    action = plugin._create_action("com.unotakashi.claudemonitor.usage", "k", {}, plugin)
    assert action.monitor.inbox.__class__ is FakeInbox and not plugin.stopped.is_set()


def test_main_parses_starts_and_waits(monkeypatch):
    class FakePlugin:
        class stopped:
            @staticmethod
            def wait():
                return True

    seen = {}
    monkeypatch.setattr(main_module, "build_plugin", lambda *a: seen.setdefault("args", a) and FakePlugin())
    main_module.main(["-port", "5", "-pluginUUID", "u", "-registerEvent", "r", "-info", "{}"], startup_delay=0)
    assert seen["args"] == (5, "u", "r")


def test_main_refuses_a_simulator_typo(monkeypatch):
    def refuse(*a):
        raise sources.SimulatorSetting("typo")

    monkeypatch.setattr(main_module, "build_plugin", refuse)
    with pytest.raises(SystemExit) as e:
        main_module.main(["-port", "5", "-pluginUUID", "u", "-registerEvent", "r", "-info", "{}"], startup_delay=0)
    assert e.value.code == 2
