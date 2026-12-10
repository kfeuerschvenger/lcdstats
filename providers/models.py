"""
Immutable snapshots and provider protocols.

Screens depend on these types only. A provider publishes a new frozen snapshot
whenever its data changes, so ``draw()`` never blocks and never sees a half
updated value.
"""

from dataclasses import dataclass
from typing import Protocol


@dataclass(frozen=True)
class MetricsSnapshot(object):
    """System metrics. Fractions are in the range 0.0 to 1.0, None means unavailable."""

    cpu: float | None = None
    mem: float | None = None
    disk: float | None = None
    temp_c: float | None = None
    uptime_seconds: float | None = None
    local_ip: str | None = None
    public_ip: str | None = None


@dataclass(frozen=True)
class WeatherData(object):
    """One successful weather observation."""

    location: str = "Unknown"
    temp_c: float = 0.0
    feelslike_c: float = 0.0
    condition_code: int = 1000
    condition_text: str = ""
    is_day: bool = True
    humidity: int = 0
    wind_kph: float = 0.0
    cloud: int = 0


@dataclass(frozen=True)
class WeatherState(object):
    """
    What the weather screen shows.

    ``data`` is the last good observation and survives failures, ``error`` is a
    short message that never contains the API key, and ``next_refresh_at`` is a
    ``time.monotonic`` timestamp, None when no request is scheduled.
    """

    data: WeatherData | None = None
    error: str | None = None
    next_refresh_at: float | None = None


@dataclass(frozen=True)
class ContainerInfo(object):
    """A Docker container as shown on screen. Status is running, stopped, paused or unknown."""

    name: str
    status: str
    uptime: str = "-"


@dataclass(frozen=True)
class ContainerState(object):
    """The container list, the last error and whether the data is simulated."""

    containers: tuple[ContainerInfo, ...] = ()
    error: str | None = None
    demo: bool = False


class MetricsProvider(Protocol):
    """Source of system metrics."""

    def snapshot(self) -> MetricsSnapshot:
        """Return the latest snapshot without blocking."""
        ...


class WeatherProvider(Protocol):
    """Source of weather data."""

    def current(self) -> WeatherState:
        """Return the latest state without blocking."""
        ...


class ContainerProvider(Protocol):
    """Source of Docker container data."""

    def list(self) -> ContainerState:
        """Return the latest state without blocking."""
        ...
