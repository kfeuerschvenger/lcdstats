"""Demo providers are deterministic, and the poller survives failing steps."""

import threading

import pytest

from providers.demo import DemoContainerProvider, DemoMetricsProvider, DemoWeatherProvider
from providers.poller import Poller


def test_demo_metrics_are_a_pure_function_of_the_clock():
    first = DemoMetricsProvider(lambda: 12.5).snapshot()
    second = DemoMetricsProvider(lambda: 12.5).snapshot()
    assert first == second


def test_demo_metrics_stay_in_range():
    for t in range(0, 600, 7):
        snapshot = DemoMetricsProvider(lambda t=t: float(t)).snapshot()
        assert 0.0 <= snapshot.cpu <= 1.0
        assert 0.0 <= snapshot.mem <= 1.0
        assert snapshot.temp_c is not None


def test_demo_metrics_use_documentation_addresses():
    snapshot = DemoMetricsProvider(lambda: 0.0).snapshot()
    assert snapshot.public_ip.startswith("203.0.113.")
    assert snapshot.local_ip.startswith("192.0.2.")


def test_demo_weather_is_complete_and_has_a_countdown():
    state = DemoWeatherProvider(lambda: 100.0, interval=900.0).current()
    assert state.error is None
    assert state.data.location
    assert state.next_refresh_at == 900.0


def test_demo_containers_rotate_with_the_clock():
    first = DemoContainerProvider(lambda: 0.0).list()
    second = DemoContainerProvider(lambda: 10.0).list()
    assert first.demo
    assert second.demo
    assert first != second
    assert DemoContainerProvider(lambda: 0.0).list() == first


def test_poller_runs_the_step_repeatedly_and_stops():
    ran = threading.Event()
    count = []

    def step():
        count.append(1)
        if len(count) >= 3:
            ran.set()
        return 0.01

    poller = Poller("test", step)
    poller.start()
    poller.start()  # idempotent
    assert ran.wait(2.0)
    poller.stop()
    settled = len(count)
    assert settled >= 3
    assert len(count) == settled


@pytest.mark.parametrize("bad", [float("nan"), float("inf"), -1.0, 0.0, "soon", None])
def test_poller_survives_an_invalid_delay(monkeypatch, bad):
    monkeypatch.setattr("providers.poller.ERROR_DELAY", 0.01)
    recovered = threading.Event()
    calls = []

    def step():
        calls.append(1)
        if len(calls) == 1:
            return bad
        recovered.set()
        return 10.0

    poller = Poller("invalid-delay", step)
    poller.start()
    assert recovered.wait(2.0)
    assert poller._thread.is_alive()
    poller.stop()


def test_poller_survives_an_exception_in_the_step(monkeypatch):
    monkeypatch.setattr("providers.poller.ERROR_DELAY", 0.01)
    recovered = threading.Event()
    calls = []

    def step():
        calls.append(1)
        if len(calls) == 1:
            raise RuntimeError("boom")
        recovered.set()
        return 10.0

    poller = Poller("flaky", step)
    poller.start()
    assert recovered.wait(2.0)
    poller.stop()
