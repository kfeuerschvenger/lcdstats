"""
Deterministic demo providers.

Every value is a pure function of the injected clock, so the same clock reading always
produces the same snapshot. Screens rendered from these providers are stable enough to
compare in tests and to capture for documentation. They never touch the network, Docker
or the host.
"""

import math
import time
from collections.abc import Callable

from providers.models import (
    ContainerInfo,
    ContainerState,
    MetricsSnapshot,
    WeatherData,
    WeatherState,
)

# Documentation address ranges (RFC 5737), never a real host.
DEMO_PUBLIC_IP = "203.0.113.42"
# TEST-NET-1 on purpose: a documentation address, so the demo never shows a real private host
DEMO_LOCAL_IP = "192.0.2.42"


class DemoMetricsProvider:
    """Smoothly varying metrics derived from the clock."""

    def __init__(self, clock: Callable[[], float] = time.monotonic) -> None:
        """Create the provider."""
        self._clock = clock

    def snapshot(self) -> MetricsSnapshot:
        """Return the snapshot for the current clock reading."""
        t = self._clock()
        return MetricsSnapshot(
            cpu=0.45 + 0.30 * math.sin(t / 7.0),
            mem=0.62 + 0.10 * math.sin(t / 31.0),
            disk=0.12,
            temp_c=62.0 + 8.0 * math.sin(t / 13.0),
            uptime_seconds=(1 * 86400) + (3 * 3600) + (20 * 60) + t,
            local_ip=DEMO_LOCAL_IP,
            public_ip=DEMO_PUBLIC_IP,
        )


class DemoWeatherProvider:
    """A fixed, plausible observation."""

    def __init__(self, clock: Callable[[], float] = time.monotonic, interval: float = 900.0) -> None:
        """Create the provider. ``interval`` drives the refresh countdown on screen."""
        self._clock = clock
        self._interval = interval

    def current(self) -> WeatherState:
        """Return the demo observation with a countdown derived from the clock."""
        remaining = self._interval - (self._clock() % self._interval)
        return WeatherState(
            data=WeatherData(
                location="Demo City",
                temp_c=21.4,
                feelslike_c=20.1,
                condition_code=1003,
                condition_text="Partly cloudy",
                is_day=True,
                humidity=58,
                wind_kph=14.0,
                cloud=40,
            ),
            next_refresh_at=self._clock() + remaining,
        )


class DemoContainerProvider:
    """A fixed list whose states rotate every ten seconds."""

    CYCLE_SECONDS = 10

    def __init__(self, clock: Callable[[], float] = time.monotonic) -> None:
        """Create the provider."""
        self._clock = clock

    def list(self) -> ContainerState:
        """Return the container list for the current clock reading."""
        cycle = int(self._clock() / self.CYCLE_SECONDS) % 3
        api_status, api_uptime = ("running", "2m") if cycle == 1 else ("stopped", "-")
        mongo_status = "running" if cycle == 2 else "paused"
        return ContainerState(
            containers=(
                ContainerInfo("postgres", "running", "2d 5h"),
                ContainerInfo("redis", "running", "1d 12h"),
                ContainerInfo("nginx", "running", "5h 23m"),
                ContainerInfo("api-backend", api_status, api_uptime),
                ContainerInfo("worker-1", "running", "3h 45m"),
                ContainerInfo("mongodb", mongo_status, "8h 12m"),
            ),
            demo=True,
        )
