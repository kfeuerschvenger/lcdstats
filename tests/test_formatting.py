"""Pure formatting helpers."""

from datetime import UTC, datetime, timedelta, timezone

import pytest

from utils.formatting import (
    format_container_uptime,
    format_countdown,
    format_percent,
    format_temperature,
    format_timezone_clock,
    format_uptime,
)


@pytest.mark.parametrize(
    ("seconds", "expected"),
    [
        (None, "N/A"),
        (0, "0m"),
        (59, "0m"),
        (60, "1m"),
        (3600, "1h 0m"),
        (3 * 3600 + 20 * 60, "3h 20m"),
        (86400 + 3 * 3600 + 20 * 60, "1d 3h 20m"),
        (400 * 86400, "400d 0h 0m"),
        (-5, "0m"),
    ],
)
def test_format_uptime(seconds, expected):
    assert format_uptime(seconds) == expected


def test_format_percent():
    assert format_percent(0.1234) == "12.3%"
    assert format_percent(0.1234, 0) == "12%"
    assert format_percent(None) == "N/A"


def test_format_temperature():
    assert format_temperature(65.04) == "65.0°C"
    assert format_temperature(None) == "N/A"


@pytest.mark.parametrize(
    ("offset", "expected"),
    [
        (timedelta(0), "09:05 GMT+0"),
        (timedelta(hours=-3), "09:05 GMT-3"),
        (timedelta(hours=2), "09:05 GMT+2"),
        (timedelta(hours=5, minutes=30), "09:05 GMT+5:30"),
        (timedelta(hours=-9, minutes=-30), "09:05 GMT-9:30"),
        (timedelta(hours=5, minutes=45), "09:05 GMT+5:45"),
        (timedelta(hours=-0, minutes=-30), "09:05 GMT-0:30"),
    ],
)
def test_format_timezone_clock_handles_fractional_offsets(offset, expected):
    now = datetime(2026, 1, 1, 9, 5, tzinfo=timezone(offset))
    assert format_timezone_clock(now) == expected


def test_format_timezone_clock_with_utc():
    assert format_timezone_clock(datetime(2026, 1, 1, 23, 59, tzinfo=UTC)) == "23:59 GMT+0"


@pytest.mark.parametrize(
    ("seconds", "expected"),
    [(0, "0:00"), (59.9, "0:59"), (61, "1:01"), (900, "15:00"), (-3, "0:00")],
)
def test_format_countdown(seconds, expected):
    assert format_countdown(seconds) == expected


@pytest.mark.parametrize(
    ("elapsed", "expected"),
    [
        (timedelta(seconds=30), "0m"),
        (timedelta(minutes=2), "2m"),
        (timedelta(hours=5, minutes=23), "5h 23m"),
        (timedelta(days=2, hours=5, minutes=59), "2d 5h"),
        (timedelta(seconds=-10), "0m"),
    ],
)
def test_format_container_uptime(elapsed, expected):
    assert format_container_uptime(elapsed) == expected
