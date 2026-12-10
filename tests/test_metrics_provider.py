"""Metrics provider tests using fixture /proc and /sys content."""

from collections import namedtuple

import pytest
import requests

from config.config import APIConfig, AppConfig
from providers import metrics
from providers.metrics import (
    RealMetricsProvider,
    cpu_fraction,
    fetch_public_ip,
    parse_cpu_times,
    parse_mem_fraction,
    parse_public_ip,
    parse_temperature,
    parse_uptime_seconds,
)

STAT_A = "cpu  100 0 100 700 100 0 0 0 0 0\ncpu0 50 0 50 350 50 0 0 0 0 0\nintr 1\n"
STAT_B = "cpu  200 0 200 800 100 0 0 0 0 0\ncpu0 100 0 100 400 50 0 0 0 0 0\nintr 2\n"

MEMINFO = """MemTotal:        1000000 kB
MemFree:          100000 kB
MemAvailable:     250000 kB
Buffers:           10000 kB
"""

DiskUsage = namedtuple("DiskUsage", "total used free")


def write_proc(tmp_path, stat=STAT_A, meminfo=MEMINFO, uptime="93600.55 1000.00\n", temp="52500\n"):
    proc = tmp_path / "proc"
    sys_root = tmp_path / "sys"
    (proc).mkdir(exist_ok=True)
    thermal = sys_root / "class" / "thermal" / "thermal_zone0"
    thermal.mkdir(parents=True, exist_ok=True)
    (proc / "stat").write_text(stat)
    (proc / "meminfo").write_text(meminfo)
    (proc / "uptime").write_text(uptime)
    if temp is not None:
        (thermal / "temp").write_text(temp)
    return proc, sys_root


def make_provider(tmp_path, monkeypatch, **overrides):
    proc, sys_root = write_proc(tmp_path, **overrides)
    monkeypatch.setattr(metrics.shutil, "disk_usage", lambda path: DiskUsage(1000, 100, 300))
    return RealMetricsProvider(
        AppConfig(),
        APIConfig(PUBLIC_IP_ENABLED=False),
        proc_root=proc,
        sys_root=sys_root,
        local_ip_lookup=lambda: "192.168.1.20",
    ), proc


class TestParsers:
    def test_cpu_times(self):
        assert parse_cpu_times(STAT_A) == (800, 1000)

    def test_cpu_times_rejects_garbage(self):
        assert parse_cpu_times("nothing useful") is None
        assert parse_cpu_times("cpu  a b c d e") is None
        assert parse_cpu_times("cpu  1 2") is None

    def test_cpu_fraction_between_samples(self):
        assert cpu_fraction((800, 1000), (900, 1200)) == pytest.approx(0.5)

    def test_cpu_fraction_without_elapsed_time(self):
        assert cpu_fraction((800, 1000), (800, 1000)) is None

    def test_memory_uses_available(self):
        assert parse_mem_fraction(MEMINFO) == pytest.approx(0.75)

    def test_memory_falls_back_to_free(self):
        assert parse_mem_fraction("MemTotal: 100 kB\nMemFree: 40 kB\n") == pytest.approx(0.6)

    def test_memory_missing_fields(self):
        assert parse_mem_fraction("garbage") is None

    def test_temperature(self):
        assert parse_temperature("52500\n") == 52.5
        assert parse_temperature("hot") is None

    def test_uptime(self):
        assert parse_uptime_seconds("93600.55 1000.00") == pytest.approx(93600.55)
        assert parse_uptime_seconds("") is None


class TestRealProvider:
    def test_first_poll_has_no_cpu_second_poll_does(self, tmp_path, monkeypatch):
        provider, proc = make_provider(tmp_path, monkeypatch)
        provider.poll_once()
        first = provider.snapshot()
        assert first.cpu is None
        assert first.mem == pytest.approx(0.75)
        assert first.temp_c == 52.5
        assert first.uptime_seconds == pytest.approx(93600.55)
        assert first.disk == pytest.approx(0.25)
        assert first.local_ip == "192.168.1.20"

        (proc / "stat").write_text(STAT_B)
        provider.poll_once()
        assert provider.snapshot().cpu == pytest.approx(2 / 3)

    def test_an_idle_sample_keeps_the_previous_cpu_value(self, tmp_path, monkeypatch):
        provider, proc = make_provider(tmp_path, monkeypatch)
        provider.poll_once()
        (proc / "stat").write_text(STAT_B)
        provider.poll_once()
        assert provider.snapshot().cpu == pytest.approx(2 / 3)
        provider.poll_once()  # same jiffies as the last sample: no time elapsed
        assert provider.snapshot().cpu == pytest.approx(2 / 3)

    def test_missing_files_give_none_not_errors(self, tmp_path, monkeypatch):
        provider, _ = make_provider(tmp_path, monkeypatch, temp=None)
        provider.poll_once()
        assert provider.snapshot().temp_c is None

    def test_missing_proc_does_not_raise(self, tmp_path, monkeypatch):
        monkeypatch.setattr(metrics.shutil, "disk_usage", lambda path: DiskUsage(1000, 100, 300))
        provider = RealMetricsProvider(
            AppConfig(),
            APIConfig(PUBLIC_IP_ENABLED=False),
            proc_root=tmp_path / "nope",
            sys_root=tmp_path / "nope",
            local_ip_lookup=lambda: None,
        )
        provider.poll_once()
        snapshot = provider.snapshot()
        assert snapshot.cpu is None
        assert snapshot.mem is None
        assert snapshot.uptime_seconds is None

    def test_disabled_public_ip_is_reported(self, tmp_path, monkeypatch):
        provider, _ = make_provider(tmp_path, monkeypatch)
        assert provider.snapshot().public_ip == "disabled"

    def test_local_ip_is_refreshed_on_a_schedule(self, tmp_path, monkeypatch):
        proc, sys_root = write_proc(tmp_path)
        monkeypatch.setattr(metrics.shutil, "disk_usage", lambda path: DiskUsage(1000, 100, 300))
        calls = []
        now = [0.0]
        provider = RealMetricsProvider(
            AppConfig(),
            APIConfig(PUBLIC_IP_ENABLED=False),
            proc_root=proc,
            sys_root=sys_root,
            local_ip_lookup=lambda: calls.append(1) or "10.0.0.1",
            clock=lambda: now[0],
        )
        provider.poll_once()
        provider.poll_once()
        assert len(calls) == 1
        now[0] = 31.0
        provider.poll_once()
        assert len(calls) == 2


class TestPublicIp:
    @pytest.mark.parametrize(
        ("text", "expected"),
        [
            ("203.0.113.7\n", "203.0.113.7"),
            ("2001:db8::1", "2001:db8::1"),
            ("<html>blocked</html>", None),
            ("999.1.1.1", None),
            ("", None),
            ("1.2.3.4; rm -rf /", None),
        ],
    )
    def test_validation(self, text, expected):
        assert parse_public_ip(text) == expected

    def test_fetch_passes_a_timeout_and_validates(self):
        seen = {}

        class Response:
            closed = False

            def __init__(self, body=b"198.51.100.9"):
                self.body = body

            def raise_for_status(self):
                pass

            def iter_content(self, chunk_size):
                for start in range(0, len(self.body), chunk_size):
                    yield self.body[start : start + chunk_size]

            def close(self):
                self.closed = True

        response = Response()

        def fake_get(url, timeout, headers, stream):
            seen.update(url=url, timeout=timeout, stream=stream)
            return response

        assert fetch_public_ip("https://example.invalid/ip", 5.0, get=fake_get) == "198.51.100.9"
        assert seen == {"url": "https://example.invalid/ip", "timeout": 5.0, "stream": True}
        assert response.closed

    def test_fetch_rejects_an_oversized_body_without_reading_it_all(self):
        read = []

        class Endless:
            def raise_for_status(self):
                pass

            def iter_content(self, chunk_size):
                while True:
                    read.append(chunk_size)
                    yield b"1" * chunk_size

            def close(self):
                pass

        def fake_get(url, timeout, headers, stream):
            return Endless()

        assert fetch_public_ip("https://example.invalid/ip", 5.0, get=fake_get) is None
        assert len(read) <= 2

    def test_fetch_never_raises(self):
        def failing_get(url, timeout, headers, stream):
            raise requests.ConnectionError("offline")

        assert fetch_public_ip("https://example.invalid/ip", 5.0, get=failing_get) is None

    def test_failed_lookup_keeps_the_last_value_and_retries_soon(self, tmp_path, monkeypatch):
        proc, sys_root = write_proc(tmp_path)
        answers = iter(["203.0.113.1", None])
        provider = RealMetricsProvider(
            AppConfig(),
            APIConfig(PUBLIC_IP_ENABLED=True, PUBLIC_IP_RETRY_INTERVAL=60.0),
            proc_root=proc,
            sys_root=sys_root,
            public_ip_lookup=lambda: next(answers),
        )
        assert provider._public_ip_step() == AppConfig().HEAVY_GATHER_INTERVAL
        assert provider.snapshot().public_ip == "203.0.113.1"
        assert provider._public_ip_step() == 60.0
        assert provider.snapshot().public_ip == "203.0.113.1"
