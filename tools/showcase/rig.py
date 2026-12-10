"""
The capture rig: demo providers, a fixed clock and the four screens.

Everything a screenshot shows comes from here, and ``assert_demo`` refuses to hand the rig
over unless every value on screen is simulated. A capture can therefore never leak a real
address, weather reading or container name into the documentation.
"""

import ipaddress
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

from bootstrap import Providers, build_screens, demo_providers
from config.config import Config, load_config
from providers.demo import DemoContainerProvider, DemoMetricsProvider, DemoWeatherProvider
from views.screen import Screen, ScreenContext

# Where the demo containers sit in their ten second state cycle (api stopped, mongodb running),
# and on the second page of the Docker list, which holds the stopped and paused rows
START_CLOCK = 28.0
# A fixed wall clock, so the on-screen time never depends on when the capture runs
FIXED_NOW = datetime(2026, 3, 14, 9, 41, tzinfo=timezone(timedelta(hours=-3)))
# RFC 5737 documentation ranges, the only addresses a demo screen may show
DOCUMENTATION_NETWORKS = tuple(
    ipaddress.ip_network(network) for network in ("192.0.2.0/24", "198.51.100.0/24", "203.0.113.0/24")
)

SCREEN_COUNT = 4
SYSTEM, WEATHER, DOCKER, DUCK = range(SCREEN_COUNT)


class ShowcaseError(Exception):
    """A capture precondition failed, for example real data would have been rendered."""


class ManualClock:
    """A monotonic clock that only moves when the capture advances it."""

    def __init__(self, value: float = START_CLOCK) -> None:
        """Start the clock at ``value`` seconds."""
        self.value = value

    def __call__(self) -> float:
        """Current reading in seconds."""
        return self.value

    def whole_seconds(self) -> float:
        """
        The reading rounded down to a whole second.

        The real metrics poller publishes once a second, so the demo providers read the clock
        this way: figures change at that pace instead of flickering on every 30 FPS frame.
        """
        return float(int(self.value))

    def advance(self, seconds: float) -> None:
        """Move the clock forward."""
        self.value += seconds


@dataclass(frozen=True)
class Rig:
    """The configuration, clock, providers and screens of one capture."""

    config: Config
    clock: ManualClock
    providers: Providers
    screens: list[Screen]


def _check_provider_types(providers: Providers) -> None:
    """Every provider must be one of the deterministic demo classes."""
    expected = (
        ("metrics", providers.metrics, DemoMetricsProvider),
        ("weather", providers.weather, DemoWeatherProvider),
        ("containers", providers.containers, DemoContainerProvider),
    )
    for name, provider, demo_class in expected:
        if type(provider) is not demo_class:
            raise ShowcaseError(f"{name} provider is {type(provider).__name__}, not {demo_class.__name__}")


def _check_address(label: str, value: str) -> None:
    """An address on screen must be inside an RFC 5737 documentation range."""
    try:
        address = ipaddress.ip_address(value)
    except ValueError:
        # Drop the cause: its message repeats the rejected value, which may be real data.
        raise ShowcaseError(f"{label} is not an IP address") from None
    if not any(address in network for network in DOCUMENTATION_NETWORKS):
        raise ShowcaseError(f"{label} is outside the RFC 5737 documentation ranges")


def _check_screens_use(providers: Providers, screens: list[Screen]) -> None:
    """The screens must read the checked providers, not some other instance."""
    if len(screens) < SCREEN_COUNT:
        raise ShowcaseError(f"expected {SCREEN_COUNT} screens, got {len(screens)}")
    wired = (
        (screens[SYSTEM], "metrics", providers.metrics),
        (screens[WEATHER], "weather", providers.weather),
        (screens[DOCKER], "containers", providers.containers),
    )
    for screen, attribute, provider in wired:
        if getattr(screen, attribute, None) is not provider:
            raise ShowcaseError(f"{type(screen).__name__} does not read the checked {attribute} provider")


def assert_demo(config: Config, providers: Providers, screens: list[Screen]) -> None:
    """Raise ``ShowcaseError`` unless the screens can only render simulated data."""
    if not config.runtime.DEMO:
        raise ShowcaseError("the demo flag is off")
    _check_provider_types(providers)
    _check_screens_use(providers, screens)
    snapshot = providers.metrics.snapshot()
    _check_address("local IP", snapshot.local_ip)
    _check_address("public IP", snapshot.public_ip)


def build_rig(providers: Providers | None = None, config: Config | None = None) -> Rig:
    """
    Build the checked rig.

    ``providers`` and ``config`` exist so a test can prove the guard rejects real data. A
    capture never passes them: the configuration is built from a literal mapping, so no
    environment variable, ``.env`` file or credential can reach it.
    """
    config = config or load_config({"LCDSTATS_DEMO": "true"})
    clock = ManualClock()
    providers = providers or demo_providers(config, clock.whole_seconds)
    context = ScreenContext.create(config, clock=clock, now=lambda: FIXED_NOW)
    screens = build_screens(context, providers)
    assert_demo(config, providers, screens)
    return Rig(config=config, clock=clock, providers=providers, screens=screens)
