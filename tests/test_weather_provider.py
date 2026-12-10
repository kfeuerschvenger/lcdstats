"""Weather provider tests. The HTTP layer is replaced, nothing touches the network."""

import logging

import pytest
import requests

from config.config import APIConfig
from providers.weather import RealWeatherProvider, describe_error, parse_weather, redact

SECRET = "s3cr3t-key-123"
PAYLOAD = {
    "location": {"name": "Oslo"},
    "current": {
        "temp_c": 3.4,
        "feelslike_c": 0.9,
        "is_day": 0,
        "humidity": 81,
        "wind_kph": 12.2,
        "cloud": 75,
        "condition": {"text": "Light rain", "code": 1183},
    },
}


class FakeResponse:
    def __init__(self, payload=None, status=200):
        self._payload = payload
        self.status_code = status

    def raise_for_status(self):
        if self.status_code >= 400:
            error = requests.HTTPError(f"{self.status_code} for https://api.invalid/?key={SECRET}")
            error.response = self
            raise error

    def json(self):
        if isinstance(self._payload, Exception):
            raise self._payload
        return self._payload


class Sequence:
    """A ``get`` replacement that returns or raises the next scripted outcome."""

    def __init__(self, *outcomes):
        self.outcomes = list(outcomes)
        self.calls = []

    def __call__(self, url, **kwargs):
        self.calls.append((url, kwargs))
        outcome = self.outcomes.pop(0)
        if isinstance(outcome, Exception):
            raise outcome
        return outcome


def make(get, **api_overrides):
    api = APIConfig(WEATHER_API_KEY=api_overrides.pop("key", SECRET), **api_overrides)
    clock = lambda: 1000.0  # noqa: E731
    return RealWeatherProvider(api, get=get, clock=clock)


class TestRedaction:
    def test_removes_the_key_verbatim(self):
        assert SECRET not in redact(f"failed with {SECRET}", SECRET)

    def test_removes_the_key_parameter_even_when_the_secret_is_unknown(self):
        text = "HTTPSConnectionPool: /v1/current.json?key=abcdef&q=Oslo"
        assert "abcdef" not in redact(text, "")
        assert "q=Oslo" in redact(text, "")

    def test_removes_url_encoded_keys(self):
        assert "a%2Fb" not in redact("key=a%2Fb", "a/b")

    @pytest.mark.parametrize(
        "error",
        [
            requests.Timeout(f"timeout ?key={SECRET}"),
            requests.ConnectionError(f"refused ?key={SECRET}"),
            requests.RequestException(f"boom ?key={SECRET}"),
            requests.exceptions.JSONDecodeError("bad", "doc", 0),
            ValueError(f"?key={SECRET}"),
        ],
    )
    def test_screen_messages_never_contain_the_key(self, error):
        assert SECRET not in describe_error(error)


class TestParsing:
    def test_complete_payload(self):
        data = parse_weather(PAYLOAD)
        assert data.location == "Oslo"
        assert data.temp_c == 3.4
        assert data.condition_code == 1183
        assert data.is_day is False
        assert data.humidity == 81

    def test_missing_optional_fields_use_defaults(self):
        data = parse_weather({"current": {"temp_c": 10}})
        assert data.location == "Unknown"
        assert data.feelslike_c == 10.0
        assert data.condition_code == 1000

    @pytest.mark.parametrize("payload", [None, [], {}, {"current": "x"}])
    def test_wrong_shape_raises(self, payload):
        with pytest.raises(ValueError):
            parse_weather(payload)


class TestProvider:
    def test_placeholder_key_makes_no_request(self):
        get = Sequence()
        provider = make(get, key="YOUR_API_KEY_HERE")
        provider.refresh()
        assert get.calls == []
        assert provider.current().error == "No API key"
        assert provider.current().data is None

    def test_success_publishes_data_and_schedules_the_next_refresh(self):
        provider = make(Sequence(FakeResponse(PAYLOAD)), WEATHER_UPDATE_INTERVAL=900.0)
        delay = provider.refresh()
        state = provider.current()
        assert delay == 900.0
        assert state.error is None
        assert state.data.location == "Oslo"
        assert state.next_refresh_at == 1900.0

    def test_request_carries_the_key_as_a_parameter_not_in_the_url(self):
        get = Sequence(FakeResponse(PAYLOAD))
        make(get).refresh()
        url, kwargs = get.calls[0]
        assert SECRET not in url
        assert kwargs["params"]["key"] == SECRET
        assert kwargs["timeout"] > 0

    def test_failure_keeps_the_last_good_data_and_retries_soon(self):
        provider = make(
            Sequence(FakeResponse(PAYLOAD), requests.ConnectionError(f"x ?key={SECRET}")),
            WEATHER_RETRY_INTERVAL=60.0,
        )
        provider.refresh()
        delay = provider.refresh()
        state = provider.current()
        assert delay == 60.0
        assert state.data.location == "Oslo"
        assert state.error == "Network error"
        assert state.next_refresh_at == 1060.0

    def test_success_after_failure_clears_the_error(self):
        provider = make(Sequence(requests.Timeout(), FakeResponse(PAYLOAD)))
        provider.refresh()
        assert provider.current().error == "API timeout"
        provider.refresh()
        assert provider.current().error is None

    def test_http_error_reports_the_status_only(self):
        provider = make(Sequence(FakeResponse(PAYLOAD, status=401)))
        provider.refresh()
        assert provider.current().error == "HTTP 401"

    def test_key_never_reaches_the_logs(self, caplog):
        caplog.set_level(logging.DEBUG, logger="lcdstats")
        provider = make(
            Sequence(
                requests.ConnectionError(f"HTTPSConnectionPool: /v1/current.json?key={SECRET}&q=Oslo"),
                FakeResponse(PAYLOAD, status=403),
                FakeResponse(ValueError(f"bad json near {SECRET}")),
            )
        )
        for _ in range(3):
            provider.refresh()
        assert caplog.records
        assert SECRET not in caplog.text
        assert SECRET not in repr(provider.current())
