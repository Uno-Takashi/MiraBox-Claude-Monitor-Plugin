"""The presenter (adapters.streamdock.presenter): snapshots and settings into picture view models."""

import pytest

from claude_monitor.adapters.streamdock import presenter
from claude_monitor.application import snapshot
from claude_monitor.application.ports import InboxContents
from claude_monitor.domain.readings import FIVE_HOUR, SEVEN_DAY
from claude_monitor.domain.usage import STALE_AFTER
from tests.factories import NOW, mod_reading, reading, window


def snap(*readings, configured=True, acknowledged=False, now=NOW):
    contents = InboxContents(tuple(readings), configured, "inbox")
    built = snapshot.build(contents, now, now - 3600)
    return snapshot.build(contents, now, now - 3600, built.sessions.waiting_keys if acknowledged else frozenset())


def test_not_set_up():
    p = presenter.usage_picture(snap(configured=False), {"meter": "seven_day", "theme": "status"})
    assert (p.label, p.value, p.caption, p.tone, p.theme) == ("WEEKLY", "--", "SET UP", "setup", "status")
    s = presenter.sessions_picture(snap(configured=False), {})
    assert (s.state, s.caption) == ("off", "SET UP")


def test_the_5_hour_window():
    p = presenter.usage_picture(snap(reading(windows=(window(FIVE_HOUR, 42.7, left=9690), window(SEVEN_DAY, 63)))), {})
    assert (p.label, p.value, p.caption, p.detail, p.reset) == ("5-HOUR", "42%", "USED", "WEEK 63%", "2h 41m")
    assert p.bar == pytest.approx(0.427) and p.pace == pytest.approx(1 - 9690 / 18000) and p.tone == "normal"
    assert not p.dim_value and not p.attention and p.theme == "mono"


@pytest.mark.parametrize(
    ("percent", "threshold", "caption", "tone"),
    [(85, "80", "NEAR LIMIT", "near"), (85, "90", "USED", "normal"), (100, "80", "LIMIT", "limit")],
)
def test_near_and_at_the_limit(percent, threshold, caption, tone):
    p = presenter.usage_picture(snap(reading(windows=(window(FIVE_HOUR, percent),))), {"threshold": threshold})
    assert (p.caption, p.tone) == (caption, tone) and p.detail == ""


def test_the_weekly_window_and_one_without_a_reset_time():
    r = reading(windows=(window(FIVE_HOUR, 42), window(SEVEN_DAY, 63, left=None)))
    p = presenter.usage_picture(snap(r), {"meter": "seven_day"})
    assert (p.label, p.value, p.detail, p.reset, p.pace) == ("WEEKLY", "63%", "5H 42%", "", None)


def test_an_old_reading_is_dimmed_with_its_age():
    r = reading(at=NOW - STALE_AFTER - 600)
    p = presenter.usage_picture(snap(r), {})
    assert p.caption == "25 MIN AGO" and p.dim_value and p.tone == "faded" and p.reset


def test_no_reading_of_the_window():
    p = presenter.usage_picture(snap(reading(windows=(window(SEVEN_DAY, 10),))), {})
    assert (p.value, p.caption, p.detail, p.bar, p.dim_value) == ("--", "NO DATA", "WEEK 10%", 0.0, True)


def test_a_waiting_session_shows_on_the_usage_controls():
    waiting = mod_reading("w", "waiting", since=NOW - 30)
    p = presenter.usage_picture(snap(reading(), waiting), {})
    assert p.attention and p.caption == "1 WAITING"
    old = presenter.usage_picture(snap(reading(at=NOW - STALE_AFTER - 60), waiting), {})
    assert old.attention and old.dim_value
    none = presenter.usage_picture(snap(waiting), {})
    assert none.attention and none.caption == "1 WAITING" and none.value == "--"
    seen = presenter.usage_picture(snap(reading(), waiting, acknowledged=True), {})
    assert not seen.attention and seen.caption == "USED"


def test_the_context_meter():
    r = reading(context_percent=91.2, model="Claude Opus Something Long")
    p = presenter.usage_picture(snap(r), {"meter": "context"})
    assert (p.label, p.value, p.caption, p.detail, p.tone) == ("CONTEXT", "91%", "NEAR LIMIT", "CLAUDE OPUS SO", "near")
    assert presenter.usage_picture(snap(reading()), {"meter": "context"}).caption == "NO DATA"
    unknown = presenter.usage_picture(snap(reading(context_percent=10, model=None)), {"meter": "context"})
    assert unknown.detail == ""


def test_the_today_meter():
    p = presenter.usage_picture(snap(reading("a", cost_usd=1.2), reading("b", cost_usd=3.6)), {"meter": "today"})
    assert (p.label, p.value, p.caption, p.detail, p.bar) == ("TODAY", "~$4.80", "EST. COST", "2 SESSIONS", None)
    one = presenter.usage_picture(snap(reading("a", cost_usd=None)), {"meter": "today"})
    assert (one.value, one.caption, one.detail, one.bar) == ("--", "NO DATA", "1 SESSION", None)
    empty = presenter.usage_picture(snap(), {"meter": "today"})
    assert empty.detail == ""
    waiting = presenter.usage_picture(snap(reading(cost_usd=1.0), mod_reading("w", "waiting")), {"meter": "today"})
    assert waiting.attention and waiting.caption == "1 WAITING"


def test_the_sessions_key():
    assert presenter.sessions_picture(snap(), {}).caption == "NO DATA"
    assert presenter.sessions_picture(snap(mod_reading("a", "idle", ended=True)), {}).caption == "NO SESSIONS"
    busy = presenter.sessions_picture(snap(mod_reading("a", "busy"), mod_reading("b", "busy")), {"theme": "accent"})
    assert (busy.state, busy.caption, busy.theme) == ("busy", "2 BUSY", "accent")
    idle = presenter.sessions_picture(snap(mod_reading("a", "idle")), {})
    assert (idle.state, idle.caption) == ("idle", "1 IDLE")
    waiting = snap(mod_reading("a", "waiting", since=NOW - 10), mod_reading("b", "idle"))
    w = presenter.sessions_picture(waiting, {})
    assert (w.state, w.caption, w.attention) == ("waiting", "1 WAITING", True)
    seen = presenter.sessions_picture(snap(*[mod_reading("a", "waiting", since=NOW - 10)], acknowledged=True), {})
    assert (seen.state, seen.caption, seen.attention) == ("idle", "1 WAITING", False)


def test_status_for_the_property_inspector():
    s = presenter.status(snap(reading(at=NOW - 10), mod_reading("a", "waiting", at=NOW - 600)))
    assert s == {
        "inbox": "inbox",
        "configured": True,
        "statusline": "just now",
        "mod": "10 min ago",
        "sessions": {"busy": 0, "waiting": 1, "idle": 0},
    }
    assert presenter.status(snap())["statusline"] is None
