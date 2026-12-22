"""The controllers (adapters.streamdock.actions): subscribing, drawing, gestures and the property inspector."""

import json

from claude_monitor.adapters.streamdock.actions import ACTIONS, action_factory
from claude_monitor.adapters.streamdock.actions.sessions import SessionsKey
from claude_monitor.adapters.streamdock.actions.usage import UsageKey, UsageKnob
from claude_monitor.application.monitor import POLL_KEY, UsageMonitor
from tests.application.fakes import FakeClock, FakeInbox, ManualScheduler, run_now
from tests.factories import NOW, mod_reading, reading

PREFIX = "com.unotakashi.claudemonitor."


class FakeWS:
    def __init__(self):
        self.sent = []

    def send(self, message):
        self.sent.append(json.loads(message))


class FakePlugin:
    def __init__(self):
        self.ws = FakeWS()
        self.timer = ManualScheduler()


def setup(*readings):
    plugin = FakePlugin()
    monitor = UsageMonitor(FakeInbox(*readings), FakeClock(), run_in_background=run_now)
    return plugin, monitor, action_factory(monitor)


def images(plugin, context):
    return [m for m in plugin.ws.sent if m["event"] == "setImage" and m["context"] == context]


def appear(create, plugin, suffix, context, settings=None, controller="Keypad"):
    action = create(PREFIX + suffix, context, settings or {}, plugin)
    action.controller = controller
    action.on_appeared()
    return action


def test_the_factory_knows_every_action():
    plugin, _, create = setup()
    assert set(ACTIONS) == {"usage", "usagekey", "sessions"}
    assert isinstance(create(PREFIX + "usage", "k", {}, plugin), UsageKnob)
    assert isinstance(create(PREFIX + "usagekey", "y", {}, plugin), UsageKey)
    assert isinstance(create(PREFIX + "sessions", "s", {}, plugin), SessionsKey)
    assert create(PREFIX + "unknown", "u", {}, plugin) is None


def test_appearing_draws_and_polls_and_identical_pictures_are_not_resent():
    plugin, monitor, create = setup(reading())
    knob = appear(create, plugin, "usage", "k", controller="Knob")
    assert plugin.ws.sent[0] == {"event": "setTitle", "context": "k", "payload": {"title": "", "target": 0}}
    assert len(images(plugin, "k")) == 2  # before the first read, then the reading
    assert POLL_KEY in plugin.timer.intervals
    plugin.timer.tick()
    assert len(images(plugin, "k")) == 2  # same picture: not sent again
    knob.on_will_disappear()
    knob.on_will_disappear()
    assert monitor.subscribers == () and POLL_KEY not in plugin.timer.intervals


def test_turning_the_knob_changes_and_saves_the_meter():
    plugin, _, create = setup(reading())
    knob = appear(create, plugin, "usage", "k", {"theme": "status"}, controller="Knob")
    knob.on_dial_rotate({"ticks": 1})
    saved = [m for m in plugin.ws.sent if m["event"] == "setSettings"]
    assert saved[-1]["payload"] == {"theme": "status", "meter": "seven_day"} and len(images(plugin, "k")) == 3
    knob.on_dial_rotate({"ticks": -5})
    knob.on_dial_rotate({"ticks": -1})  # already at the first: nothing saved
    knob.on_dial_rotate({})
    assert [m["payload"]["meter"] for m in plugin.ws.sent if m["event"] == "setSettings"] == ["seven_day", "five_hour"]


def test_pressing_or_tapping_the_knob_reads_again():
    plugin, monitor, create = setup(reading())
    knob = appear(create, plugin, "usage", "k", controller="Knob")
    reads = monitor.inbox.reads
    knob.on_dial_up({})
    knob.on_touch_tap({})
    assert monitor.inbox.reads == reads + 2


def test_the_key_steps_through_the_meters_and_wraps():
    plugin, _, create = setup(reading())
    key = appear(create, plugin, "usagekey", "y", {"meter": "today"})
    key.on_key_up({"settings": {"meter": "today", "theme": "accent"}})
    assert key.settings == {"meter": "five_hour", "theme": "accent"}
    key.on_key_up({})
    assert key.settings["meter"] == "seven_day"


def test_settings_from_the_property_inspector_redraw():
    plugin, _, create = setup(reading())
    key = appear(create, plugin, "usagekey", "y")
    before = len(images(plugin, "y"))
    key.on_did_receive_settings({"theme": "accent"})
    assert len(images(plugin, "y")) == before + 1


def test_the_sessions_key_acknowledges():
    plugin, monitor, create = setup(mod_reading("a", "waiting", since=NOW - 10))
    key = appear(create, plugin, "sessions", "s")
    knob = appear(create, plugin, "usage", "k", controller="Knob")
    assert monitor.snapshot().unanswered
    key.on_key_up({})
    assert not monitor.snapshot().unanswered and monitor.snapshot().acknowledged == {"a@" + str(NOW - 10)}
    assert len(images(plugin, "s")) >= 3 and len(images(plugin, "k")) >= 2
    key.on_delete_action({})
    knob.on_delete_action({})
    assert monitor.subscribers == ()


def test_the_property_inspector_asks_for_the_status():
    plugin, _, create = setup(reading(at=NOW - 30))
    key = appear(create, plugin, "usagekey", "y")
    key.on_send_to_plugin({"request": "status"})
    key.on_send_to_plugin({"request": "other"})
    answers = [m for m in plugin.ws.sent if m["event"] == "sendToPropertyInspector"]
    assert len(answers) == 1 and answers[0]["payload"]["status"]["statusline"] == "just now"
    assert answers[0]["action"] == PREFIX + "usagekey"
