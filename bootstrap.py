"""Builds the providers and screens for a configuration."""

from collections.abc import Callable
from dataclasses import dataclass

from config.config import Config
from logger import get_logger
from providers.containers import RealContainerProvider
from providers.demo import DemoContainerProvider, DemoMetricsProvider, DemoWeatherProvider
from providers.metrics import RealMetricsProvider
from providers.models import ContainerProvider, MetricsProvider, WeatherProvider
from providers.weather import RealWeatherProvider
from views.fourth_screen import FourthScreen
from views.main_screen import MainScreen
from views.screen import Screen, ScreenContext
from views.secondary_screen import SecondaryScreen
from views.third_screen import ThirdScreen

logger = get_logger("Bootstrap")


@dataclass
class Providers(object):
    """The three data sources the screens read."""

    metrics: MetricsProvider
    weather: WeatherProvider
    containers: ContainerProvider

    def _all(self) -> tuple[MetricsProvider, WeatherProvider, ContainerProvider]:
        return (self.metrics, self.weather, self.containers)

    def start(self) -> None:
        """Start the background threads of every provider that has them."""
        for provider in self._all():
            start = getattr(provider, "start", None)
            if start:
                start()

    def stop(self, timeout: float = 0.25) -> None:
        """
        Signal every provider to stop, waiting at most ``timeout`` seconds for each thread.

        The threads are daemons, so one stuck in a network request cannot hold the process up.
        """
        for provider in self._all():
            stop = getattr(provider, "stop", None)
            if stop:
                stop(timeout)


def build_providers(config: Config) -> Providers:
    """Real providers, or deterministic demo ones when the configuration asks for simulated data."""
    if config.runtime.DEMO:
        logger.info("Demo mode: using simulated metrics, weather and containers")
        return demo_providers(config)

    logger.info("Using real metrics, weather and containers")
    return Providers(
        metrics=RealMetricsProvider(config.app, config.api),
        weather=RealWeatherProvider(config.api),
        containers=RealContainerProvider(config.docker),
    )


def demo_providers(config: Config, clock: Callable[[], float] | None = None) -> Providers:
    """Demo providers, optionally driven by a fixed clock."""
    args = (clock,) if clock else ()
    return Providers(
        metrics=DemoMetricsProvider(*args),
        weather=DemoWeatherProvider(*args, interval=config.api.WEATHER_UPDATE_INTERVAL),
        containers=DemoContainerProvider(*args),
    )


def build_screens(context: ScreenContext, providers: Providers) -> list[Screen]:
    """The four screens, in display order."""
    return [
        MainScreen(context, providers.metrics),
        SecondaryScreen(context, providers.weather),
        ThirdScreen(context, providers.containers),
        FourthScreen(context),
    ]
