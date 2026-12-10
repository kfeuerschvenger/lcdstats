"""Container provider tests with a fake Docker client. No daemon is contacted."""

from datetime import UTC, datetime, timedelta

import pytest

from config.config import DockerConfig
from providers.containers import (
    RealContainerProvider,
    map_status,
    parse_started_at,
)

NOW = datetime(2026, 1, 10, 12, 0, 0, tzinfo=UTC)


class FakeApi:
    def __init__(self, containers, started_at):
        self.containers_data = containers
        self.started_at = started_at
        self.list_calls = 0
        self.inspect_calls = []
        self.fail = False

    def containers(self, all=False):
        self.list_calls += 1
        if self.fail:
            raise OSError("daemon gone")
        return self.containers_data

    def inspect_container(self, container_id):
        self.inspect_calls.append(container_id)
        return {"State": {"StartedAt": self.started_at}}


class FakeClient:
    def __init__(self, api):
        self.api = api
        self.closed = False

    def close(self):
        self.closed = True


RAW = [
    {"Id": "a" * 64, "Names": ["/postgres"], "State": "running"},
    {"Id": "b" * 64, "Names": ["/job"], "State": "exited"},
    {"Id": "c" * 64, "Names": ["/db"], "State": "paused"},
    {"Id": "d" * 64, "Names": ["/odd"], "State": "restarting"},
]


def make(api=None, factory=None):
    api = api or FakeApi(RAW, "2026-01-08T07:00:00.123456789Z")
    clock = [0.0]
    provider = RealContainerProvider(
        DockerConfig(),
        client_factory=factory or (lambda: FakeClient(api)),
        clock=lambda: clock[0],
        now=lambda: NOW,
    )
    return provider, api, clock


class TestHelpers:
    @pytest.mark.parametrize(
        ("state", "expected"),
        [("running", "running"), ("EXITED", "stopped"), ("paused", "paused"), ("restarting", "unknown")],
    )
    def test_map_status(self, state, expected):
        assert map_status(state) == expected

    def test_parse_started_at_with_nanoseconds(self):
        assert parse_started_at("2026-01-08T07:00:00.123456789Z") == datetime(2026, 1, 8, 7, 0, tzinfo=UTC)

    @pytest.mark.parametrize("value", ["", "0001-01-01T00:00:00Z", "yesterday"])
    def test_parse_started_at_rejects_unusable_values(self, value):
        assert parse_started_at(value) is None


class TestProvider:
    def test_lists_containers_with_status_and_uptime(self):
        provider, _, _ = make()
        delay = provider.refresh()
        state = provider.list()
        assert delay == DockerConfig().CONTAINER_UPDATE_INTERVAL
        assert state.error is None
        assert [(c.name, c.status) for c in state.containers] == [
            ("postgres", "running"),
            ("job", "stopped"),
            ("db", "paused"),
            ("odd", "unknown"),
        ]
        assert state.containers[0].uptime == "2d 5h"
        assert state.containers[1].uptime == "-"

    def test_only_running_containers_are_inspected_and_results_are_cached(self):
        provider, api, clock = make()
        provider.refresh()
        provider.refresh()
        assert api.inspect_calls == ["a" * 64]
        clock[0] = 61.0
        provider.refresh()
        assert len(api.inspect_calls) == 2

    def test_a_restarted_container_shows_its_new_uptime_inside_the_cache_window(self):
        raw = [{"Id": "a" * 64, "Names": ["/postgres"], "State": "running", "Status": "Up 3 hours"}]
        api = FakeApi(raw, "2026-01-10T09:00:00Z")
        provider, _, _ = make(api=api)
        provider.refresh()
        assert provider.list().containers[0].uptime == "3h 0m"

        api.started_at = "2026-01-10T11:59:58Z"
        api.containers_data = [{**raw[0], "Status": "Up 2 seconds"}]
        provider.refresh()  # same fake clock, so the TTL has not expired
        assert provider.list().containers[0].uptime == "0m"
        assert len(api.inspect_calls) == 2

    def test_the_docker_client_is_created_with_a_timeout(self, monkeypatch):
        import sys
        import types

        seen = {}

        class Client:
            def ping(self):
                pass

        def from_env(**kwargs):
            seen.update(kwargs)
            return Client()

        monkeypatch.setitem(sys.modules, "docker", types.SimpleNamespace(from_env=from_env))
        from providers.containers import connect_docker

        connect_docker()
        assert seen["timeout"] > 0

    def test_connection_failure_sets_an_error_and_retries(self):
        def failing():
            raise ConnectionError("no daemon at unix:///var/run/docker.sock")

        provider, _, _ = make(factory=failing)
        delay = provider.refresh()
        assert delay < 60
        assert provider.list().error == "No connection"
        assert provider.list().containers == ()

    def test_missing_sdk_is_reported(self):
        def no_sdk():
            raise ImportError("docker")

        provider, _, _ = make(factory=no_sdk)
        provider.refresh()
        assert provider.list().error == "Docker SDK not installed"

    def test_error_clears_and_client_reconnects_after_recovery(self):
        api = FakeApi(RAW, "2026-01-08T07:00:00Z")
        clients = []

        def factory():
            clients.append(FakeClient(api))
            return clients[-1]

        provider, _, _ = make(api=api, factory=factory)
        provider.refresh()
        api.fail = True
        provider.refresh()
        state = provider.list()
        assert state.error == "Request failed"
        assert len(state.containers) == 4  # the last good list is kept
        assert clients[0].closed

        api.fail = False
        provider.refresh()
        assert provider.list().error is None
        assert len(clients) == 2

    def test_stale_cache_entries_are_dropped(self):
        provider, api, _ = make()
        provider.refresh()
        api.containers_data = []
        provider.refresh()
        assert provider._started_at_cache == {}


def test_uptime_for_a_recent_container():
    api = FakeApi(RAW[:1], (NOW - timedelta(minutes=5)).strftime("%Y-%m-%dT%H:%M:%SZ"))
    provider, _, _ = make(api=api)
    provider.refresh()
    assert provider.list().containers[0].uptime == "5m"
