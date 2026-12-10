"""Each screen renders headless with demo providers."""

import logging
from dataclasses import replace
from datetime import datetime, timedelta, timezone

import pytest
from PIL import Image

from bootstrap import build_screens
from config.config import PROJECT_ROOT
from providers.models import (
    ContainerInfo,
    ContainerState,
    MetricsSnapshot,
    WeatherData,
    WeatherState,
)
from rendering import FrameCache, compose_frame
from views.fourth_screen import FourthScreen
from views.main_screen import MainScreen
from views.screen import Screen
from views.secondary_screen import SecondaryScreen
from views.third_screen import ThirdScreen

SIZE = (128, 128)


def distinct_colors(image: Image.Image) -> int:
    return len(image.getcolors(maxcolors=100000) or [])


class StaticMetrics:
    def __init__(self, snapshot):
        self._snapshot = snapshot

    def snapshot(self):
        return self._snapshot


class StaticWeather:
    def __init__(self, state):
        self._state = state

    def current(self):
        return self._state


class StaticContainers:
    def __init__(self, state):
        self._state = state

    def list(self):
        return self._state


def test_every_screen_renders_a_non_empty_128_square_image(context, providers):
    for screen in build_screens(context, providers):
        frame = compose_frame(screen, SIZE)
        assert frame.size == SIZE
        assert frame.mode == "RGB"
        assert distinct_colors(frame) > 1, f"{type(screen).__name__} drew nothing"


def test_rendering_is_deterministic_for_a_fixed_clock(context, providers):
    first = [compose_frame(s, SIZE).tobytes() for s in build_screens(context, providers)]
    second = [compose_frame(s, SIZE).tobytes() for s in build_screens(context, providers)]
    assert first == second


def test_draw_does_not_need_update_to_have_run(context, providers):
    # Screens read only the latest snapshot, so the first frame is complete
    screen = MainScreen(context, providers.metrics)
    assert distinct_colors(compose_frame(screen, SIZE)) > 4


class TestMainScreen:
    def test_unavailable_metrics_render_as_na(self, context):
        screen = MainScreen(context, StaticMetrics(MetricsSnapshot()))
        frame = compose_frame(screen, SIZE)
        assert distinct_colors(frame) > 1

    def test_extreme_values_do_not_raise(self, context):
        snapshot = MetricsSnapshot(
            cpu=1.0,
            mem=0.0,
            disk=1.0,
            temp_c=120.0,
            uptime_seconds=1e9,
            local_ip="255.255.255.255",
            public_ip="2001:db8:85a3:8d3:1319:8a2e:370:7348",
        )
        compose_frame(MainScreen(context, StaticMetrics(snapshot)), SIZE)

    def test_clock_text_follows_the_injected_time(self, context, providers):
        screen = MainScreen(context, providers.metrics)
        a = compose_frame(screen, SIZE).tobytes()
        later = context_at_hour(context, hour=16)
        b = compose_frame(MainScreen(later, providers.metrics), SIZE).tobytes()
        assert a != b


def context_at_hour(context, hour):
    fixed = datetime(2026, 3, 14, hour, 9, tzinfo=timezone(timedelta(hours=-3)))
    return replace(context, now=lambda: fixed)


class TestWeatherScreen:
    def render(self, context, state):
        return compose_frame(SecondaryScreen(context, StaticWeather(state)), SIZE)

    def test_loading(self, context, clock):
        a = self.render(context, WeatherState()).tobytes()
        clock.value += 0.5
        b = self.render(context, WeatherState()).tobytes()
        assert a != b  # the dots animate

    def test_error_without_data(self, context):
        assert distinct_colors(self.render(context, WeatherState(error="No API key"))) > 1

    def test_error_with_retry_countdown(self, context, clock):
        state = WeatherState(error="Network error", next_refresh_at=clock.value + 60)
        assert distinct_colors(self.render(context, state)) > 1

    def test_stale_data_is_marked_with_a_warning(self, context, clock):
        data = WeatherData(location="Oslo", temp_c=3.0, condition_code=1183)
        fresh = self.render(context, WeatherState(data=data, next_refresh_at=clock.value + 60))
        stale = self.render(
            context, WeatherState(data=data, error="API timeout", next_refresh_at=clock.value + 60)
        )
        assert fresh.tobytes() != stale.tobytes()

    @pytest.mark.parametrize("code", [1000, 1003, 1135, 1195, 1225, 1237, 1276, 1282, 9999])
    @pytest.mark.parametrize("is_day", [True, False])
    def test_known_and_unknown_condition_codes_render(self, context, code, is_day):
        data = WeatherData(location="A very long location name indeed", condition_code=code, is_day=is_day)
        assert distinct_colors(self.render(context, WeatherState(data=data))) > 1

    def test_countdown_never_goes_negative(self, context, clock):
        data = WeatherData(location="Oslo")
        self.render(context, WeatherState(data=data, next_refresh_at=clock.value - 500))


class TestDockerScreen:
    def render(self, context, state):
        return compose_frame(ThirdScreen(context, StaticContainers(state)), SIZE)

    def test_error_without_containers(self, context):
        assert distinct_colors(self.render(context, ContainerState(error="No connection"))) > 1

    def test_no_containers(self, context):
        assert distinct_colors(self.render(context, ContainerState())) > 1

    def test_pages_rotate_when_there_are_many_containers(self, context, clock):
        containers = tuple(ContainerInfo(f"svc-{i}", "running", "1h 0m") for i in range(8))
        state = ContainerState(containers=containers)
        clock.value = 0.0
        first = self.render(context, state).tobytes()
        clock.value = context.config.docker.PAGE_SECONDS + 0.1
        second = self.render(context, state).tobytes()
        assert first != second

    @pytest.mark.parametrize(
        ("count", "pages", "per_page"), [(1, 1, 1), (5, 1, 5), (6, 2, 3), (11, 3, 4), (12, 3, 4)]
    )
    def test_pages_are_balanced(self, context, count, pages, per_page):
        screen = ThirdScreen(context, StaticContainers(ContainerState()))
        _, total_pages, rows = screen._page(count)
        assert (total_pages, rows) == (pages, per_page)

    def test_stale_list_is_still_drawn_with_an_error(self, context):
        state = ContainerState(containers=(ContainerInfo("db", "running", "2d 1h"),), error="Request failed")
        assert distinct_colors(self.render(context, state)) > 1

    def test_unknown_status_renders(self, context):
        state = ContainerState(containers=(ContainerInfo("x" * 40, "weird"),))
        self.render(context, state)


class TestFourthScreen:
    def test_missing_gif_shows_a_placeholder(self, context, tmp_path):
        screen = FourthScreen(context, gif_path=str(tmp_path / "absent.gif"))
        assert screen.frames == []
        assert distinct_colors(compose_frame(screen, SIZE)) > 1

    def test_missing_gif_is_logged_once_not_per_frame(self, context, tmp_path, caplog):
        caplog.set_level(logging.DEBUG, logger="lcdstats")
        screen = FourthScreen(context, gif_path=str(tmp_path / "absent.gif"))
        for _ in range(120):
            screen.update(1 / 30)
            compose_frame(screen, SIZE)
        warnings = [r for r in caplog.records if r.levelno >= logging.WARNING]
        assert len(warnings) == 1
        assert "not found" in warnings[0].message

    def test_corrupt_gif_falls_back_to_the_placeholder(self, context, tmp_path):
        broken = tmp_path / "broken.gif"
        broken.write_bytes(b"GIF89a-not-really")
        screen = FourthScreen(context, gif_path=str(broken))
        assert screen.frames == []
        compose_frame(screen, SIZE)

    def make_gif(self, path, durations):
        frames = [Image.new("RGB", (16, 16), color=(i * 80, 255 - i * 80, 30)) for i in range(len(durations))]
        frames[0].save(path, save_all=True, append_images=frames[1:], duration=durations, loop=0)

    def test_gif_frames_advance_with_time(self, context, tmp_path):
        path = tmp_path / "anim.gif"
        self.make_gif(path, [100, 100, 100])
        screen = FourthScreen(context, gif_path=str(path))
        assert len(screen.frames) == 3
        assert screen.frames[0].size == SIZE
        screen.update(0.05)
        assert screen.current_frame_index == 0
        screen.update(0.06)
        assert screen.current_frame_index == 1
        screen.update(0.2)
        assert screen.current_frame_index == 0  # wrapped around

    def test_a_long_pause_does_not_spin_forever(self, context, tmp_path):
        path = tmp_path / "anim.gif"
        self.make_gif(path, [100, 100])
        screen = FourthScreen(context, gif_path=str(path))
        screen.update(3600.0)
        assert 0 <= screen.current_frame_index < 2

    def test_zero_duration_frames_do_not_advance_every_call(self, context, tmp_path):
        path = tmp_path / "anim.gif"
        self.make_gif(path, [0, 0, 0])
        screen = FourthScreen(context, gif_path=str(path))
        screen.update(0.001)
        assert screen.current_frame_index == 0
        assert all(duration >= 0.02 for duration in screen.durations)

    def test_gif_is_drawn(self, context, tmp_path):
        path = tmp_path / "anim.gif"
        self.make_gif(path, [100, 100])
        screen = FourthScreen(context, gif_path=str(path))
        assert distinct_colors(compose_frame(screen, SIZE)) >= 1

    def test_a_placeholder_has_a_constant_cache_key(self, context, tmp_path):
        screen = FourthScreen(context, gif_path=str(tmp_path / "absent.gif"))
        first = screen.cache_key()
        second = screen.cache_key()
        assert first is not None
        assert first == second

    def test_a_single_frame_gif_has_a_constant_cache_key(self, context, tmp_path):
        path = tmp_path / "still.gif"
        self.make_gif(path, [100])
        screen = FourthScreen(context, gif_path=str(path))
        assert len(screen.frames) == 1
        assert screen.cache_key() is not None

    def test_reads_within_one_gif_frame_share_a_key_and_the_next_frame_changes_it(self, context, tmp_path):
        path = tmp_path / "anim.gif"
        self.make_gif(path, [100, 100, 100])
        screen = FourthScreen(context, gif_path=str(path))
        first = screen.cache_key()
        assert first is not None
        screen.update(0.03)
        assert screen.cache_key() == first
        screen.update(0.03)
        assert screen.cache_key() == first
        screen.update(0.05)
        second = screen.cache_key()
        assert second is not None
        assert second != first

    def test_the_key_follows_the_gif_durations(self, context, tmp_path):
        path = tmp_path / "anim.gif"
        self.make_gif(path, [100, 300])
        screen = FourthScreen(context, gif_path=str(path))
        keys = []
        for _ in range(12):
            screen.update(0.05)
            keys.append(screen.cache_key())
        assert keys[0] != keys[1]
        assert set(keys[1:7]) == {keys[1]}  # the second frame lasts 300 ms, six loop iterations of 50 ms

    def test_a_cached_animation_composes_once_per_gif_frame(self, context, tmp_path):
        path = tmp_path / "anim.gif"
        self.make_gif(path, [100, 100])
        screen = FourthScreen(context, gif_path=str(path))
        cache = FrameCache()
        changed = []
        for _ in range(8):
            screen.update(0.05)
            changed.append(cache.compose(screen, SIZE)[1])
        assert changed == [True, True, False, True, False, True, False, True]

    def test_gif_file_handle_is_released(self, context, tmp_path):
        path = tmp_path / "anim.gif"
        self.make_gif(path, [100, 100])
        FourthScreen(context, gif_path=str(path))
        path.unlink()  # fails on Windows if the file is still open

    def test_the_shipped_duck_gif_loads_and_animates(self, context):
        shipped = PROJECT_ROOT / "resources" / "duck.gif"
        with Image.open(shipped) as gif:
            assert gif.size == SIZE
            assert gif.n_frames == 6
        screen = FourthScreen(context, gif_path=str(shipped))
        assert len(screen.frames) == 6
        assert all(frame.size == SIZE for frame in screen.frames)
        assert screen.durations == pytest.approx([0.16, 0.14, 0.16, 0.32, 0.14, 0.32])
        screen.update(0.17)
        assert screen.current_frame_index == 1


def test_default_gif_path_comes_from_the_configuration(context):
    screen = FourthScreen(context)
    assert str(screen.gif_path) == context.config.visual.GIF_DEFAULT_PATH


class TestBaseCacheKey:
    def test_a_screen_is_never_reused_by_default(self, context):
        assert Screen(context).cache_key() is None

    def test_a_static_screen_has_a_constant_key(self, context):
        class Still(Screen):
            STATIC = True

        class Other(Screen):
            STATIC = True

        screen = Still(context)
        first = screen.cache_key()
        assert first == screen.cache_key()
        assert first != Other(context).cache_key()
