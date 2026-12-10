"""Shared fixtures. Nothing here touches the network, Docker or hardware."""

from datetime import datetime, timedelta, timezone

import pytest

from bootstrap import demo_providers
from config.config import Config, load_config
from views.screen import ScreenContext


class FixedClock:
    """A monotonic clock the test advances by hand."""

    def __init__(self, value: float = 100.0) -> None:
        self.value = value

    def __call__(self) -> float:
        return self.value


@pytest.fixture
def config() -> Config:
    return load_config({"LCDSTATS_DEMO": "true"})


@pytest.fixture
def clock() -> FixedClock:
    return FixedClock()


@pytest.fixture
def context(config, clock) -> ScreenContext:
    fixed_now = datetime(2026, 3, 14, 15, 9, tzinfo=timezone(timedelta(hours=-3)))
    return ScreenContext.create(config, clock=clock, now=lambda: fixed_now)


@pytest.fixture
def providers(config, clock):
    return demo_providers(config, clock)
