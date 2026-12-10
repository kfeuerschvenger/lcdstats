"""The capture pipeline: a still lands at the right size, and real data is refused."""

import hashlib
import subprocess
from dataclasses import replace
from pathlib import Path

import pytest
from PIL import Image

from bootstrap import Providers, build_screens, demo_providers
from config.config import load_config
from providers.demo import DemoContainerProvider, DemoMetricsProvider, DemoWeatherProvider
from providers.models import MetricsSnapshot
from tools.showcase import capture, hero
from tools.showcase.bezel import SCREEN_SIZE, LcdFrame, canvas_size
from tools.showcase.hero import Step, hero_frames
from tools.showcase.rig import DOCKER, DUCK, SYSTEM, WEATHER, ShowcaseError, assert_demo, build_rig
from views.screen import ScreenContext


class RealLookingMetrics:
    """Not a demo class, and it reports a private LAN address."""

    def snapshot(self) -> MetricsSnapshot:
        return MetricsSnapshot(
            cpu=0.1,
            mem=0.1,
            disk=0.1,
            temp_c=40.0,
            uptime_seconds=1.0,
            local_ip="192.168.1.20",
            public_ip="203.0.113.42",
        )


def test_still_capture_writes_raw_and_framed_images(tmp_path):
    written = capture.capture_stills(tmp_path, ["system"])

    assert {path.name for path in written} == {"system.png", "system-framed.png"}
    with Image.open(tmp_path / "system.png") as raw, Image.open(tmp_path / "system-framed.png") as framed:
        assert raw.size == (SCREEN_SIZE, SCREEN_SIZE)
        assert framed.size == canvas_size()


def test_every_screen_slug_renders(tmp_path):
    capture.capture_stills(tmp_path, ["weather", "docker", "duck"])

    assert sorted(path.name for path in tmp_path.glob("*-framed.png")) == [
        "docker-framed.png",
        "duck-framed.png",
        "weather-framed.png",
    ]


def test_guard_rejects_a_non_demo_provider():
    config = load_config({"LCDSTATS_DEMO": "true"})
    providers = Providers(
        metrics=RealLookingMetrics(), weather=DemoWeatherProvider(), containers=DemoContainerProvider()
    )

    with pytest.raises(ShowcaseError, match="RealLookingMetrics"):
        build_rig(providers=providers, config=config)


def test_guard_rejects_the_demo_flag_being_off():
    config = load_config({"LCDSTATS_DEMO": "false", "WEATHER_API_KEY": "unused"})

    with pytest.raises(ShowcaseError, match="demo flag"):
        build_rig(config=config)


def test_guard_rejects_a_non_documentation_address(monkeypatch):
    monkeypatch.setattr(DemoMetricsProvider, "snapshot", lambda self: RealLookingMetrics().snapshot())

    with pytest.raises(ShowcaseError, match="outside the RFC 5737"):
        build_rig()


def test_hero_frames_follow_the_script_at_the_application_frame_rate():
    rig = build_rig()
    script = (Step(0.5), Step(0.2, held=True), Step(0.3))

    frames = list(hero_frames(rig, LcdFrame(), script))

    assert len(frames) == round(1.0 * rig.config.app.FPS)
    assert {frame.size for frame in frames} == {canvas_size()}


def drive_script(rig, script):
    """Run the script through a real manager and return the screen index at each frame."""
    return [manager.current_index for manager in hero.step_script(rig, script)]


def test_hero_script_visits_every_screen_and_returns_to_system():
    rig = build_rig()
    indexes = drive_script(rig, hero.make_script(rig.config.app))

    visited = [
        index for position, index in enumerate(indexes) if position == 0 or index != indexes[position - 1]
    ]
    assert visited == [SYSTEM, WEATHER, DOCKER, DUCK, SYSTEM]


def test_hero_frames_are_identical_across_independent_rigs():
    script = (Step(0.5), hero.short_press(build_rig().config.app), Step(0.5))

    def digest():
        sha = hashlib.sha256()
        for image in hero_frames(build_rig(), LcdFrame(), script):
            sha.update(image.tobytes())
        return sha.hexdigest()

    first, second = digest(), digest()

    assert first == second


def test_hero_frames_refuse_a_hold_that_would_complete_the_long_press():
    rig = build_rig()
    script = (Step(rig.config.app.LONG_PRESS_THRESHOLD, held=True),)
    frames = hero_frames(rig, LcdFrame(), script)

    with pytest.raises(ShowcaseError, match="long press"):
        next(frames)


def test_hero_long_press_ring_stays_below_the_threshold_and_the_tap_above_the_debounce():
    app = build_rig().config.app

    assert max(step.seconds for step in hero.make_script(app) if step.held) < app.LONG_PRESS_THRESHOLD
    assert hero.short_press(app).seconds > 2 * app.DEBOUNCE_SECONDS


def test_hero_frames_refuse_a_device_that_turns_off(monkeypatch):
    rig = build_rig()
    monkeypatch.setattr(hero.ScreenManager, "update", lambda self, dt: setattr(self, "device_on", False))

    frames = hero_frames(rig, LcdFrame(), (Step(0.5),))

    with pytest.raises(ShowcaseError, match="turned off"):
        next(frames)


def test_find_ffmpeg_fails_when_it_is_absent(monkeypatch):
    monkeypatch.delenv("FFMPEG", raising=False)
    monkeypatch.setattr(hero.shutil, "which", lambda name: None)

    with pytest.raises(ShowcaseError, match="ffmpeg not found"):
        hero.find_ffmpeg()


def test_run_ffmpeg_maps_a_failing_process_to_a_showcase_error(monkeypatch):
    def fail(command, **kwargs):
        raise subprocess.CalledProcessError(1, command, stderr="line one\nbad input")

    monkeypatch.setattr(hero.subprocess, "run", fail)

    with pytest.raises(ShowcaseError, match="bad input"):
        hero.run_ffmpeg("ffmpeg", "-i", "nothing")


def test_run_ffmpeg_maps_a_missing_binary_to_a_showcase_error(monkeypatch):
    def missing(command, **kwargs):
        raise FileNotFoundError("no such file: ffmpeg")

    monkeypatch.setattr(hero.subprocess, "run", missing)

    with pytest.raises(ShowcaseError, match="ffmpeg failed: no such file"):
        hero.run_ffmpeg("ffmpeg", "-i", "nothing")


def test_a_failing_mp4_encode_leaves_the_output_directory_untouched(tmp_path, monkeypatch):
    monkeypatch.setattr(hero, "hero_frames", lambda rig, frame: iter(()))
    monkeypatch.setattr(hero, "encode_gif", lambda ffmpeg, frames, fps, target: target.write_bytes(b"gif"))

    def fail(ffmpeg, frames, fps, target):
        raise ShowcaseError("ffmpeg failed: boom")

    monkeypatch.setattr(hero, "encode_mp4", fail)
    out_dir = tmp_path / "out"
    out_dir.mkdir()
    (out_dir / "hero.gif").write_bytes(b"old")

    rig = build_rig()

    with pytest.raises(ShowcaseError, match="boom"):
        hero.capture_hero(rig, out_dir, "ffmpeg")

    assert [path.name for path in out_dir.iterdir()] == ["hero.gif"]
    assert (out_dir / "hero.gif").read_bytes() == b"old"


def test_the_staging_names_are_removed_when_the_swap_fails(tmp_path, monkeypatch):
    fake_encoder(monkeypatch, 10)

    def fail(source, target):
        raise OSError("locked")

    monkeypatch.setattr(hero.os, "replace", fail)
    out_dir = tmp_path / "out"

    rig = build_rig()

    with pytest.raises(OSError, match="locked"):
        hero.capture_hero(rig, out_dir, "ffmpeg")

    assert list(out_dir.iterdir()) == []


def fake_encoder(monkeypatch, size):
    """Replace ffmpeg with a function that writes ``size`` bytes to the target file."""
    monkeypatch.setattr(hero, "hero_frames", lambda rig, frame: iter(()))
    monkeypatch.setattr(hero, "run_ffmpeg", lambda ffmpeg, *args: Path(args[-1]).write_bytes(b"x" * size))


def test_gif_over_the_size_limit_fails_without_touching_the_output_directory(tmp_path, monkeypatch):
    fake_encoder(monkeypatch, hero.MAX_GIF_BYTES + 1)
    out_dir = tmp_path / "out"
    rig = build_rig()

    with pytest.raises(ShowcaseError, match="byte limit"):
        hero.capture_hero(rig, out_dir, "ffmpeg")

    assert not out_dir.exists()


def test_hero_files_reach_the_output_directory_only_after_both_encodes(tmp_path, monkeypatch):
    fake_encoder(monkeypatch, 10)
    out_dir = tmp_path / "out"

    written = hero.capture_hero(build_rig(), out_dir, "ffmpeg")

    assert sorted(path.name for path in written) == ["hero.gif", "hero.mp4"]
    assert sorted(path.name for path in out_dir.iterdir()) == ["hero.gif", "hero.mp4"]


def test_guard_rejects_a_screen_wired_to_another_provider_instance():
    rig = build_rig()
    other = Providers(
        metrics=rig.providers.metrics, weather=DemoWeatherProvider(), containers=rig.providers.containers
    )
    screens = build_screens(ScreenContext.create(rig.config), other)

    with pytest.raises(ShowcaseError, match="weather provider"):
        assert_demo(rig.config, rig.providers, screens)


def test_guard_rejects_a_public_address_outside_the_documentation_ranges(monkeypatch):
    real = MetricsSnapshot(
        cpu=0.1, mem=0.1, disk=0.1, temp_c=40.0, uptime_seconds=1.0, local_ip="192.0.2.7", public_ip="8.8.8.8"
    )
    monkeypatch.setattr(DemoMetricsProvider, "snapshot", lambda self: real)

    with pytest.raises(ShowcaseError, match="public IP is outside") as caught:
        build_rig()

    assert "8.8.8.8" not in str(caught.value)


def test_guard_rejects_a_missing_screen():
    rig = build_rig()

    with pytest.raises(ShowcaseError, match="expected 4 screens"):
        assert_demo(rig.config, rig.providers, rig.screens[:3])


def test_guard_rejects_a_demo_subclass():
    class Sneaky(DemoMetricsProvider):
        pass

    config = load_config({"LCDSTATS_DEMO": "true"})
    providers = Providers(metrics=Sneaky(), weather=DemoWeatherProvider(), containers=DemoContainerProvider())

    with pytest.raises(ShowcaseError, match="Sneaky"):
        build_rig(providers=providers, config=config)


def test_hand_built_rig_cannot_bypass_the_guard_when_capturing(tmp_path):
    rig = build_rig()
    broken = replace(
        rig,
        screens=rig.screens[:1]
        + build_screens(ScreenContext.create(rig.config), demo_providers(rig.config))[1:],
    )

    with pytest.raises(ShowcaseError):
        capture.capture_stills(tmp_path, ["system"], broken)


def test_an_unknown_slug_among_valid_ones_is_rejected():
    with pytest.raises(ShowcaseError, match="unknown slug nope"):
        capture.select_slugs("system,nope,duck")


def test_run_keeps_going_after_an_unexpected_error(tmp_path, monkeypatch, capsys):
    def take(slug, out_dir):
        if slug == "system":
            raise RuntimeError("boom")
        return [out_dir / f"{slug}.png"]

    monkeypatch.setattr(capture, "take_shot", take)

    assert capture.run(tmp_path, ["system", "docker"]) == 1
    output = capsys.readouterr().out
    assert "FAIL system: RuntimeError: boom" in output
    assert "OK   docker" in output


def test_capture_run_reports_fail_and_a_non_zero_exit_for_an_unknown_slug(monkeypatch, capsys):
    monkeypatch.setenv("SLUGS", "nope")

    assert capture.main(["--out", "unused"]) == 1
    assert "FAIL" in capsys.readouterr().out


def test_capture_run_reports_ok_per_shot(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("SLUGS", "docker")

    assert capture.main(["--out", str(tmp_path)]) == 0
    assert capsys.readouterr().out.startswith("OK   docker")
    assert (tmp_path / "docker.png").is_file()


def test_slug_filter_keeps_the_order_given():
    assert capture.select_slugs("duck, system") == ["duck", "system"]
    assert capture.select_slugs(None) == list(capture.ALL_SLUGS)
