"""Frame reuse: screens that report a cache key are composed again only when it changes."""

from datetime import datetime, timedelta, timezone

import pytest
from PIL import ImageChops

from bootstrap import build_screens
from config.config import AppConfig
from input_handler import InputHandler
from rendering import FrameCache, compose_frame
from screen_manager import ScreenManager
from views.screen import ScreenContext

SIZE = (128, 128)
ZONE = timezone(timedelta(hours=-3))


class CountingScreen:
    def __init__(self, key):
        self.key = key
        self.draws = 0

    def cache_key(self):
        return self.key

    def draw(self, draw, image):
        self.draws += 1


class Button:
    down = False

    def __call__(self):
        return self.down


def same_pixels(a, b) -> bool:
    return ImageChops.difference(a, b).getbbox() is None


class TestFrameCache:
    def test_an_equal_key_reuses_the_frame(self):
        screen, cache = CountingScreen(("a",)), FrameCache()
        first, first_changed = cache.compose(screen, SIZE)
        second, second_changed = cache.compose(screen, SIZE)
        assert (first_changed, second_changed) == (True, False)
        assert second is first
        assert screen.draws == 1

    def test_a_new_key_composes_again(self):
        screen, cache = CountingScreen(("a",)), FrameCache()
        cache.compose(screen, SIZE)
        screen.key = ("b",)
        _, changed = cache.compose(screen, SIZE)
        assert changed
        assert screen.draws == 2

    def test_no_key_means_no_reuse(self):
        screen, cache = CountingScreen(None), FrameCache()
        cache.compose(screen, SIZE)
        _, changed = cache.compose(screen, SIZE)
        assert changed
        assert screen.draws == 2

    def test_a_different_size_composes_again(self):
        screen, cache = CountingScreen(("a",)), FrameCache()
        cache.compose(screen, SIZE)
        frame, changed = cache.compose(screen, (64, 64))
        assert changed
        assert frame.size == (64, 64)

    def test_a_screen_without_cache_key_is_always_composed(self):
        class Plain:
            draws = 0

            def draw(self, draw, image):
                self.draws += 1

        screen, cache = Plain(), FrameCache()
        cache.compose(screen, SIZE)
        cache.compose(screen, SIZE)
        assert screen.draws == 2


@pytest.fixture
def clock_state():
    return {"clock": 100.0, "now": datetime(2026, 3, 14, 15, 9, 10, tzinfo=ZONE)}


@pytest.fixture
def live_context(config, clock_state):
    return ScreenContext.create(config, clock=lambda: clock_state["clock"], now=lambda: clock_state["now"])


@pytest.fixture
def manager(live_context, providers):
    handler = InputHandler(AppConfig(), clock=lambda: 0.0, button_reader=Button())
    screens = build_screens(live_context, providers)
    return ScreenManager(screens, handler, AppConfig())


class TestScreenKeys:
    def test_the_main_screen_ignores_seconds_but_not_the_displayed_minute(
        self, live_context, providers, clock_state
    ):
        main = build_screens(live_context, providers)[0]
        first = main.cache_key()
        clock_state["now"] = clock_state["now"].replace(second=50)
        assert main.cache_key() == first
        clock_state["now"] = clock_state["now"].replace(minute=10)
        assert main.cache_key() != first

    def test_the_fourth_screen_dance_is_keyed_by_its_gif_frame(self, live_context, providers):
        screen = build_screens(live_context, providers)[3]
        assert len(screen.frames) > 1
        first = screen.cache_key()
        assert first is not None
        screen.update(screen.durations[0] + 0.001)
        assert screen.cache_key() != first

    @pytest.mark.parametrize("index", [0, 1, 2])
    def test_a_reused_frame_equals_a_fresh_one(self, live_context, providers, index):
        screen = build_screens(live_context, providers)[index]
        cache = FrameCache()
        cached, _ = cache.compose(screen, SIZE)
        reused, changed = cache.compose(screen, SIZE)
        assert not changed
        assert same_pixels(reused, compose_frame(screen, SIZE))
        assert same_pixels(cached, reused)


class TestManagerKey:
    def test_a_static_screen_has_a_key_that_follows_the_screen_index(self, manager):
        manager.update(0.0)
        first = manager.cache_key()
        assert first is not None
        manager.handle_button_press()
        manager.update(0.0)
        assert manager.cache_key() != first

    def test_the_fourth_screen_key_changes_with_its_gif_frame(self, manager):
        manager.current_index = 3
        manager.update(0.0)
        first = manager.cache_key()
        assert first is not None
        manager.update(manager.screens[3].durations[0] + 0.001)
        assert manager.cache_key() != first

    def test_a_press_in_progress_is_never_reused(self, manager):
        manager.update(0.0)
        assert manager.cache_key() is not None
        manager.current_press_duration = 1.0  # the progress ring may be on screen
        assert manager.cache_key() is None

    def test_the_progress_ring_is_drawn_over_a_cached_screen(self, manager):
        cache = FrameCache()
        manager.update(0.0)
        idle, _ = cache.compose(manager, SIZE)
        manager.current_press_duration = 1.5
        ringed, changed = cache.compose(manager, SIZE)
        assert changed
        assert not same_pixels(idle, ringed)
        manager.current_press_duration = 0.0
        _, changed_back = cache.compose(manager, SIZE)
        assert changed_back  # the ring frame is not served for an idle screen

    def test_a_switched_off_display_has_a_constant_key(self, manager):
        manager.toggle_device_state()
        manager.update(0.0)
        assert manager.cache_key() == ("off", None)
