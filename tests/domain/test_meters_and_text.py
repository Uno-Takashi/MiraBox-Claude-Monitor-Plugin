"""The meters, their settings, and the short texts (domain.meters, domain.text)."""

from claude_monitor.domain import meters, text
from claude_monitor.domain.readings import FIVE_HOUR, SEVEN_DAY


def test_meters_parse_turn_and_wrap():
    assert meters.parse_meter("seven_day") == SEVEN_DAY
    assert meters.parse_meter("nope") == meters.parse_meter(None) == FIVE_HOUR
    assert meters.turned(FIVE_HOUR, 1) == SEVEN_DAY
    assert meters.turned(FIVE_HOUR, -3) == FIVE_HOUR  # stops at the first
    assert meters.turned(SEVEN_DAY, 10) == meters.TODAY  # stops at the last
    assert meters.following(meters.TODAY) == FIVE_HOUR and meters.following(FIVE_HOUR) == SEVEN_DAY


def test_threshold_and_theme_settings():
    assert meters.parse_threshold("70") == 70 and meters.parse_threshold(90) == 90
    assert meters.parse_threshold("75") == meters.parse_threshold("x") == meters.parse_threshold(None) == 80
    assert meters.parse_theme("accent") == "accent" and meters.parse_theme("neon") == meters.parse_theme(3) == "mono"


def test_the_other_window():
    assert meters.other_window(FIVE_HOUR) == SEVEN_DAY and meters.other_window(SEVEN_DAY) == FIVE_HOUR
    assert meters.other_window(meters.CONTEXT) is None


def test_durations():
    assert text.duration(-5) == text.duration(59) == "<1m"
    assert text.duration(38 * 60 + 59) == "38m"
    assert text.duration(2 * 3600 + 41 * 60 + 30) == "2h 41m"
    assert text.duration(3 * 86400 + 4 * 3600 + 59) == "3d 4h"


def test_ages_money_and_percent():
    assert text.age(10) == "1 MIN AGO" and text.age(25 * 60) == "25 MIN AGO"
    assert text.age(3 * 3600) == "3 H AGO" and text.age(2 * 86400) == "2 D AGO"
    assert text.money(4.8) == "~$4.80" and text.money(123.9) == "~$123"
    assert text.percent(42.9) == "42%" and text.percent(-1) == "0%"
