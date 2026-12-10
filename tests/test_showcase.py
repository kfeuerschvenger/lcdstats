"""The capture pipeline: a still lands at the right size, and real data is refused."""

import pytest
from PIL import Image

from bootstrap import Providers
from config.config import load_config
from providers.demo import DemoContainerProvider, DemoMetricsProvider, DemoWeatherProvider
from providers.models import MetricsSnapshot
from tools.showcase import capture
from tools.showcase.bezel import SCREEN_SIZE, LcdFrame, canvas_size
from tools.showcase.hero import Step, hero_frames
from tools.showcase.rig import ShowcaseError, build_rig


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
