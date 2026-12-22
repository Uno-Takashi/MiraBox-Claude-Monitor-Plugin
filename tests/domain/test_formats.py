"""The inbox formats (domain.formats): the status line input and the mod's records, read defensively."""

import math

import pytest

from claude_monitor.domain import formats
from claude_monitor.domain.readings import FIVE_HOUR, MOD, SEVEN_DAY, STATUS_LINE
from tests.factories import NOW, mod_json, status_line_json


def test_a_status_line_input_gives_its_windows_cost_context_and_model():
    r = formats.parse_status_line(status_line_json(), "wsl-Ubuntu--abc-123", NOW)
    assert r.source == STATUS_LINE and r.session_id == "abc-123" and r.environment == "wsl-Ubuntu"
    assert r.captured_at == NOW == r.updated_at and r.model == "Opus" and r.cost_usd == 1.25
    assert r.context_percent == 23.5
    assert [(w.kind, w.percent, w.resets_at) for w in r.windows] == [
        (FIVE_HOUR, 42.0, NOW + 9000),
        (SEVEN_DAY, 63.0, NOW + 3 * 86400),
    ]
    assert r.state is None and not r.ended


def test_only_documented_fields_are_kept():
    r = formats.parse_status_line(status_line_json(), "linux--abc-123", NOW)
    assert "/home/someone" not in repr(r)  # paths and names are never read


def test_a_status_line_input_without_rate_limits_or_with_odd_values():
    data = status_line_json()
    del data["rate_limits"]
    data["model"] = {"id": "claude-x"}
    data["context_window"]["used_percentage"] = None
    data["cost"] = "free"
    r = formats.parse_status_line(data, "linux--abc-123", NOW)
    assert r.windows == () and r.model == "claude-x" and r.context_percent is None and r.cost_usd is None


def test_bad_windows_are_skipped():
    data = status_line_json()
    data["rate_limits"] = {
        "five_hour": {"used_percentage": "42"},
        "seven_day": {"used_percentage": math.nan},
        "Bad Kind": {"used_percentage": 1},
        "spend_limit": {"used_percentage": 140, "resets_at": True},
        "other": "x",
    }
    r = formats.parse_status_line(data, "linux--abc-123", NOW)
    assert [(w.kind, w.percent, w.resets_at) for w in r.windows] == [("spend_limit", 140.0, None)]


def test_the_session_comes_from_the_json_else_the_file_name():
    data = status_line_json()
    data["session_id"] = "../../etc"
    assert formats.parse_status_line(data, "linux--from-name", NOW).session_id == "from-name"
    assert formats.parse_status_line(data, "linux--../x", NOW) is None
    assert formats.parse_status_line([1], "linux--abc", NOW) is None


@pytest.mark.parametrize(
    ("stem", "expected"),
    [
        ("wsl-Ubuntu--abc", ("wsl-Ubuntu", "abc")),
        ("abc", ("unknown", "abc")),
        ("bad env!--abc", ("unknown", "abc")),
        ("darwin--a--b", ("darwin", "a--b")),
    ],
)
def test_file_names(stem, expected):
    assert formats.split_name(stem) == expected


def test_a_mod_record():
    r = formats.parse_mod(mod_json(status="waiting", model=" Op\x00us "), NOW)  # written at NOW: clocks agree
    assert r.source == MOD and r.session_id == "m-1" and r.environment == "windows"
    assert r.captured_at == NOW and r.model == "Opus" and r.cost_usd == 0.5 and r.context_percent == 12
    assert [(w.kind, w.percent) for w in r.windows] == [(FIVE_HOUR, 23.5), (SEVEN_DAY, 41.2)]
    assert r.state.status == "waiting" and r.state.since == NOW - 30 and r.state.waiting_for is None


def test_a_mod_records_figures_are_as_old_as_their_measurement():
    r = formats.parse_mod(mod_json(measured_at=(NOW - 600) * 1000), NOW)
    assert r.captured_at == NOW - 600 and r.updated_at == NOW and r.written_at == NOW


def test_a_mod_record_from_a_skewed_clock_is_moved_onto_the_readers_clock():
    """Claude Code in WSL two hours ahead of Windows: every time keeps its distance from the write."""
    ahead = 7200
    data = mod_json(status="waiting", now=NOW + ahead, measured_at=(NOW + ahead - 600) * 1000)
    r = formats.parse_mod(data, NOW)  # the file's modification time, on the reader's clock
    assert r.updated_at == NOW and r.captured_at == NOW - 600 and r.state.since == NOW - 30
    assert r.state.key == f"m-1@{(NOW + ahead - 30) * 1000}"  # identity from the mod's own value: stable


def test_a_mod_record_with_missing_or_odd_parts():
    data = mod_json(
        environment="no spaces allowed",
        captured_at="later",
        rate_limits=[{"kind": "five_hour"}, "x", {"kind": 3, "percent": 1}],
        state={"status": "sleeping"},
        ended=True,
    )
    r = formats.parse_mod(data, NOW - 7)
    assert r.environment == "unknown" and r.captured_at == NOW - 7 == r.updated_at and r.windows == ()
    assert r.state is None and r.ended
    waiting = formats.parse_mod(mod_json(state={"status": "waiting", "waiting_for": "permission prompt"}), NOW)
    assert waiting.state.since is None and waiting.state.waiting_for == "permission prompt"
    assert formats.parse_mod(mod_json(rate_limits="none"), NOW).windows == ()


@pytest.mark.parametrize(
    "data",
    [[], mod_json(format=2), mod_json(source="statusline"), mod_json(session_id=""), mod_json(session_id=7)],
)
def test_not_a_mod_record(data):
    assert formats.parse_mod(data, NOW) is None
