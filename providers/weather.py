"""Weather provider for WeatherAPI.com, running in a background thread."""

import re
import threading
import time
from collections.abc import Callable
from urllib.parse import quote, quote_plus

import requests

from config.config import APIConfig
from logger import get_logger
from providers.models import WeatherData, WeatherState
from providers.poller import Poller

logger = get_logger("Weather")

USER_AGENT = "lcdstats"
REDACTED = "***"
_KEY_PARAMETER = re.compile(r"(?i)(\bkey=)[^&\s'\"]+")


def redact(text: str, secret: str) -> str:
    """Remove the API key from text, both verbatim and as a ``key=`` query parameter."""
    if secret:
        for variant in {secret, quote(secret), quote_plus(secret)}:
            text = text.replace(variant, REDACTED)
    return _KEY_PARAMETER.sub(rf"\1{REDACTED}", text)


# The first matching entry wins, so a subclass has to come before its parent
_ERROR_MESSAGES: tuple[tuple[tuple[type[Exception], ...], str], ...] = (
    ((requests.exceptions.JSONDecodeError,), "Bad response"),
    ((requests.Timeout,), "API timeout"),
    ((requests.ConnectionError,), "Network error"),
    ((requests.RequestException,), "Request failed"),
    ((ValueError, KeyError, TypeError), "Bad response"),
)


def describe_error(error: Exception) -> str:
    """Short, key-free message for the screen. The exception text is never used."""
    if isinstance(error, requests.HTTPError):
        status = getattr(error.response, "status_code", None)
        return f"HTTP {status}" if status else "HTTP error"
    for kinds, message in _ERROR_MESSAGES:
        if isinstance(error, kinds):
            return message
    return "Unexpected error"


def _number(value: object, default: float) -> float:
    """Convert a JSON value to a float, falling back to ``default`` when it is not numeric."""
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def parse_weather(payload: object) -> WeatherData:
    """Build a WeatherData from the API JSON. Raises ValueError when the shape is wrong."""
    if not isinstance(payload, dict) or not isinstance(payload.get("current"), dict):
        raise ValueError("missing current conditions")
    current = payload["current"]
    location = payload.get("location") if isinstance(payload.get("location"), dict) else {}
    condition = current.get("condition") if isinstance(current.get("condition"), dict) else {}
    temp = _number(current.get("temp_c"), 0.0)
    return WeatherData(
        location=str(location.get("name") or "Unknown"),
        temp_c=temp,
        feelslike_c=_number(current.get("feelslike_c"), temp),
        condition_code=int(_number(condition.get("code"), 1000)),
        condition_text=str(condition.get("text") or ""),
        is_day=_number(current.get("is_day"), 1) == 1,
        humidity=int(_number(current.get("humidity"), 0)),
        wind_kph=_number(current.get("wind_kph"), 0.0),
        cloud=int(_number(current.get("cloud"), 0)),
    )


class RealWeatherProvider(object):
    """
    Fetches weather in the background. The last good observation survives failures.

    No request is made while the API key is the placeholder.
    """

    def __init__(
        self,
        api: APIConfig,
        *,
        get: Callable[..., requests.Response] | None = None,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        """Create the provider. Nothing runs until ``start()``. ``get`` defaults to ``requests.get``."""
        self._api = api
        self._get = get
        self._clock = clock
        self._lock = threading.Lock()
        self._state = WeatherState()
        self._poller = Poller("weather", self.refresh)

    def start(self) -> None:
        """Start the background thread."""
        self._poller.start()

    def stop(self, timeout: float = 2.0) -> None:
        """Stop the background thread, waiting at most ``timeout`` seconds."""
        self._poller.stop(timeout)

    def current(self) -> WeatherState:
        """Return the latest state."""
        with self._lock:
            return self._state

    def refresh(self) -> float:
        """Fetch once and publish the result. Returns the delay before the next fetch."""
        last_data = self.current().data

        if not self._api.weather_configured:
            self._publish(WeatherState(data=None, error="No API key", next_refresh_at=None))
            return self._api.WEATHER_UPDATE_INTERVAL

        try:
            data = self._fetch()
        except Exception as error:
            message = describe_error(error)
            logger.warning("Weather update failed: %s", message)
            logger.debug(redact(str(error), self._api.WEATHER_API_KEY))
            delay = self._api.WEATHER_RETRY_INTERVAL
            self._publish(WeatherState(data=last_data, error=message, next_refresh_at=self._clock() + delay))
            return delay

        logger.info("Weather updated: %s, %.0f C", data.location, data.temp_c)
        delay = self._api.WEATHER_UPDATE_INTERVAL
        self._publish(WeatherState(data=data, error=None, next_refresh_at=self._clock() + delay))
        return delay

    def _fetch(self) -> WeatherData:
        # Looked up on every call so a patched ``requests.get`` is honoured
        get = self._get or requests.get
        response = get(
            self._api.WEATHER_API_URL,
            params={"key": self._api.WEATHER_API_KEY, "q": self._api.WEATHER_LOCATION},
            headers={"User-Agent": USER_AGENT},
            timeout=self._api.WEATHER_TIMEOUT,
        )
        response.raise_for_status()
        return parse_weather(response.json())

    def _publish(self, state: WeatherState) -> None:
        with self._lock:
            self._state = state
