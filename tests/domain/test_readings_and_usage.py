"""Readings, rate-limit windows and how readings combine (domain.readings, domain.usage)."""

import pytest

from claude_monitor.domain import usage
from claude_monitor.domain.readings import FIVE_HOUR, MOD, SEVEN_DAY, STATUS_LINE, RateWindow, SessionState
from tests.factories import NOW, mod_reading, reading, window


def test_a_window_knows_when_it_resets_and_how_far_it_is():
    w = window(FIVE_HOUR, 42, left=3600)
    assert not w.expired(NOW) and w.expired(NOW + 3600)
    assert w.seconds_left(NOW) == 3600 and w.seconds_left(NOW + 7200) == 0
    assert w.elapsed(NOW) == pytest.approx(0.8)  # 4 of 5 hours gone
    assert window(SEVEN_DAY, 1, left=7 * 86400).elapsed(NOW) == 0
    assert window(SEVEN_DAY, 1, left=8 * 86400).elapsed(NOW) == 0  # clamped


def test_a_window_without_a_reset_or_of_unknown_length():
    no_reset = RateWindow(FIVE_HOUR, 10)
    assert not no_reset.expired(NOW) and no_reset.seconds_left(NOW) is None and no_reset.elapsed(NOW) is None
    assert RateWindow("spend_limit", 10, NOW + 60).elapsed(NOW) is None


def test_reading_finds_its_windows():
    r = reading()
    assert r.window(FIVE_HOUR).percent == 42 and r.window("nope") is None


def test_the_current_reading_of_each_window_and_reset_windows_go():
    old = reading("a", at=NOW - 100, windows=(window(FIVE_HOUR, 10),))
    new = reading("b", MOD, at=NOW - 10, windows=(window(FIVE_HOUR, 30), window(SEVEN_DAY, 5, left=-1)))
    best = usage.latest_windows([old, new], NOW)
    assert set(best) == {FIVE_HOUR}  # the weekly one has reset
    assert best[FIVE_HOUR].window.percent == 30 and best[FIVE_HOUR].source == MOD
    assert not best[FIVE_HOUR].stale(NOW) and best[FIVE_HOUR].stale(NOW + usage.STALE_AFTER + 11)


def test_usage_only_grows_within_a_window_so_old_figures_written_again_never_win():
    active = reading("active", at=NOW - 600, windows=(window(FIVE_HOUR, 47),))  # measured 10 minutes ago
    idle = reading("idle", at=NOW - 3600, windows=(window(FIVE_HOUR, 30),), updated_at=NOW - 1)  # rewritten just now
    best = usage.latest_windows([idle, active], NOW)[FIVE_HOUR]
    assert best.window.percent == 47 and best.captured_at == NOW - 600
    again = reading("other", at=NOW - 60, windows=(window(FIVE_HOUR, 47, left=9030),))  # same share, newer, 30 s off
    assert usage.latest_windows([active, again], NOW)[FIVE_HOUR].captured_at == NOW - 60


def test_a_later_window_wins_even_with_a_lower_share():
    before = reading("a", at=NOW - 30, windows=(window(FIVE_HOUR, 95, left=60),))
    after = reading("b", at=NOW - 300, windows=(window(FIVE_HOUR, 3, left=5 * 3600),))
    assert usage.latest_windows([before, after], NOW)[FIVE_HOUR].window.percent == 3


def test_windows_without_a_reset_time_go_by_their_measure_time():
    a = reading("a", at=NOW - 30, windows=(window(FIVE_HOUR, 5, left=None),))
    b = reading("b", at=NOW - 300, windows=(window(FIVE_HOUR, 50, left=None),))
    assert usage.latest_windows([a, b], NOW)[FIVE_HOUR].window.percent == 5
    timed = reading("c", at=NOW - 900, windows=(window(FIVE_HOUR, 20),))
    assert usage.latest_windows([a, b, timed], NOW)[FIVE_HOUR].window.percent == 20  # a reset time beats none


def test_latest_by_session_and_context():
    a1 = reading("a", at=NOW - 50, context_percent=10)
    a2 = reading("a", at=NOW - 20, context_percent=20)
    b = reading("b", at=NOW - 30, context_percent=None)
    ended = mod_reading("c", at=NOW - 1, context_percent=90, ended=True)
    a0 = reading("a", at=NOW - 90)
    assert usage.latest_by_session([a1, a2, b, a0])["a"] is a2
    assert usage.latest_context([a1, a2, b, ended]) is a2
    assert usage.latest_context([b]) is None


def test_today_sums_each_sessions_latest_cost_since_midnight():
    start = NOW - 1000
    rs = [
        reading("a", at=NOW - 500, cost_usd=1.0),
        reading("a", at=NOW - 100, cost_usd=2.5),  # a's latest
        reading("a", at=NOW - 300, cost_usd=1.5),
        reading("b", MOD, at=NOW - 50, cost_usd=0.5),
        reading("c", at=NOW - 10, cost_usd=None),  # counted, no cost
        reading("d", at=start - 1, cost_usd=9.0),  # yesterday
        reading("e", at=start - 600, cost_usd=7.0, updated_at=NOW),  # yesterday's figures, written again today
    ]
    t = usage.today(rs, start)
    assert t.cost_usd == pytest.approx(3.0) and t.sessions == 3
    assert usage.today([reading("x", at=NOW, cost_usd=None)], start) == usage.Today(None, 1)


def test_sessions_counts_the_mods_newest_state_per_session():
    rs = [
        mod_reading("a", "idle", at=NOW - 100),
        mod_reading("a", "busy", at=NOW - 10),
        mod_reading("b", "waiting", at=NOW - 5, since=NOW - 40),
        mod_reading("c", "waiting", at=NOW - 6, since=None),  # since falls back to when it was read
        mod_reading("d", "idle", at=NOW - 1, ended=True),
        mod_reading("e", "idle"),
        reading("f", STATUS_LINE),  # status line readings have no state
        mod_reading("g", "busy", at=NOW - 50, state=None),
        mod_reading("a", "waiting", at=NOW - 200),  # older than a's newest: ignored
    ]
    s = usage.sessions(rs)
    assert (s.busy, s.waiting, s.idle, s.total) == (1, 2, 1, 4)
    assert s.waiting_keys == {f"b@{NOW - 40}", f"c@{None}"}  # c's wait has no start: its key says so


def test_a_busy_or_waiting_state_not_written_for_hours_counts_as_idle():
    crashed = mod_reading("a", "busy", at=NOW - usage.STATE_EXPIRES - 60)
    away = mod_reading("b", "waiting", at=NOW - usage.STATE_EXPIRES - 60)
    fresh = mod_reading("c", "waiting", at=NOW - 60)
    s = usage.sessions([crashed, away, fresh], NOW)
    assert (s.busy, s.waiting, s.idle) == (0, 1, 2) and s.waiting_keys == {f"c@{fresh.state.since}"}
    assert usage.sessions([crashed]).busy == 1  # without the time, nothing expires


def test_the_write_time_decides_a_sessions_latest_state():
    measured = mod_reading("a", "busy", at=NOW - 300, updated_at=NOW - 300)
    later = mod_reading("a", "waiting", at=NOW - 300, updated_at=NOW - 5)  # same figures, a newer state
    assert usage.sessions([later, measured]).waiting == 1
    assert later.written_at == NOW - 5 and reading("x").written_at == reading("x").captured_at


def test_a_wait_keeps_the_key_the_parser_gave_it():
    keyed = mod_reading("a", "waiting", state=SessionState("waiting", None, NOW - 1, key="a@1799999999000"))
    assert usage.sessions([keyed]).waiting_keys == {"a@1799999999000"}


def test_sessions_ignores_an_unknown_status():
    odd = mod_reading("a", "sleeping")
    assert usage.sessions([odd]) == usage.Sessions()


def test_level_and_shown_percent():
    assert usage.level(79.9, 80) == usage.NORMAL
    assert usage.level(80, 80) == usage.NEAR
    assert usage.level(100, 80) == usage.LIMIT and usage.level(120, 80) == usage.LIMIT
    assert usage.shown_percent(99.6) == 99 and usage.shown_percent(-3) == 0
