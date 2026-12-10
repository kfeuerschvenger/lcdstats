"""Configuration loading tests. No test reads the real environment."""

from pathlib import Path

import pytest

from config.config import PLACEHOLDER_API_KEY, PROJECT_ROOT, Config, load_config


def test_empty_environment_gives_defaults():
    config = load_config({})
    assert config.api.WEATHER_API_KEY == PLACEHOLDER_API_KEY
    assert config.api.weather_configured is False
    assert config.runtime.DISPLAY_MODE == "auto"
    assert config.runtime.ESP32_HOST == ""
    assert config.api.PUBLIC_IP_ENABLED is True
    assert config.problems == ()


def test_values_are_read_from_the_mapping():
    config = load_config(
        {
            "DISPLAY_MODE": "esp32",
            "ESP32_HOST": "192.0.2.10",
            "ESP32_PORT": "9000",
            "WEATHER_API_KEY": "abc123",
            "WEATHER_LOCATION": "Oslo",
            "WEATHER_UPDATE_INTERVAL": "120",
        }
    )
    assert config.runtime.DISPLAY_MODE == "esp32"
    assert config.runtime.ESP32_HOST == "192.0.2.10"
    assert config.display.ESP32_PORT == 9000
    assert config.api.weather_configured is True
    assert config.api.WEATHER_LOCATION == "Oslo"
    assert config.api.WEATHER_UPDATE_INTERVAL == 120.0


def test_empty_values_from_compose_fall_back_to_defaults():
    config = load_config({"WEATHER_API_KEY": "", "WEATHER_LOCATION": "  ", "DISPLAY_MODE": ""})
    assert config.api.WEATHER_API_KEY == PLACEHOLDER_API_KEY
    assert config.api.WEATHER_LOCATION == Config().api.WEATHER_LOCATION
    assert config.runtime.DISPLAY_MODE == "auto"


def test_malformed_numbers_do_not_raise_and_are_reported():
    config = load_config({"WEATHER_UPDATE_INTERVAL": "soon", "ESP32_PORT": "0"})
    assert config.api.WEATHER_UPDATE_INTERVAL == 900.0
    assert config.display.ESP32_PORT == 8080
    assert len(config.problems) == 2


@pytest.mark.parametrize("value", ["nan", "inf", "-inf", "NaN"])
def test_non_finite_weather_interval_is_rejected(value):
    config = load_config({"WEATHER_UPDATE_INTERVAL": value})
    assert config.api.WEATHER_UPDATE_INTERVAL == 900.0
    assert any("WEATHER_UPDATE_INTERVAL" in problem for problem in config.problems)


@pytest.mark.parametrize("value", ["65536", "99999999999999999999", "-1"])
def test_an_esp32_port_outside_the_valid_range_is_rejected(value):
    config = load_config({"ESP32_PORT": value})
    assert config.display.ESP32_PORT == 8080
    assert any("ESP32_PORT" in problem for problem in config.problems)


def test_the_highest_esp32_port_is_accepted():
    assert load_config({"ESP32_PORT": "65535"}).display.ESP32_PORT == 65535


def test_gpio_chip_is_configurable():
    assert load_config({}).hardware.GPIO_CHIP == "/dev/gpiochip0"
    assert load_config({"GPIO_CHIP": "/dev/gpiochip4"}).hardware.GPIO_CHIP == "/dev/gpiochip4"


def test_panel_offsets_default_to_zero_and_are_configurable():
    hardware = load_config({}).hardware
    assert (hardware.COLUMN_OFFSET, hardware.ROW_OFFSET) == (0, 0)
    hardware = load_config({"PANEL_COLUMN_OFFSET": "2", "PANEL_ROW_OFFSET": "3"}).hardware
    assert (hardware.COLUMN_OFFSET, hardware.ROW_OFFSET) == (2, 3)


@pytest.mark.parametrize("name", ["PANEL_COLUMN_OFFSET", "PANEL_ROW_OFFSET"])
@pytest.mark.parametrize("value", ["-1", "65", "two"])
def test_an_invalid_panel_offset_is_rejected(name, value):
    hardware = load_config({name: value}).hardware
    config = load_config({name: value})
    assert (hardware.COLUMN_OFFSET, hardware.ROW_OFFSET) == (0, 0)
    assert any(name in problem for problem in config.problems)


def test_too_small_weather_interval_is_rejected():
    config = load_config({"WEATHER_UPDATE_INTERVAL": "5"})
    assert config.api.WEATHER_UPDATE_INTERVAL == 900.0
    assert config.problems


def test_unknown_display_mode_falls_back_to_auto():
    config = load_config({"DISPLAY_MODE": "hologram"})
    assert config.runtime.DISPLAY_MODE == "auto"
    assert any("DISPLAY_MODE" in problem for problem in config.problems)


@pytest.mark.parametrize(
    ("env", "expected"),
    [
        ({"LCDSTATS_DEMO": "true"}, True),
        ({"LCDSTATS_DEMO": "0"}, False),
        ({"IS_RASPBERRY": "true"}, False),
        ({"IS_RASPBERRY": "false"}, True),
        ({"LCDSTATS_DEMO": "no", "IS_RASPBERRY": "false"}, False),
    ],
)
def test_demo_flag(env, expected):
    assert load_config(env).runtime.DEMO is expected


def test_public_ip_lookup_can_be_disabled():
    assert load_config({"LCDSTATS_PUBLIC_IP": "off"}).api.PUBLIC_IP_ENABLED is False


def test_api_key_is_not_in_repr():
    config = load_config({"WEATHER_API_KEY": "super-secret-key"})
    assert "super-secret-key" not in repr(config)
    assert "super-secret-key" not in repr(config.api)


def test_config_is_frozen():
    config = load_config({})
    with pytest.raises(AttributeError):
        config.app.FPS = 60  # type: ignore[misc]


def test_asset_paths_do_not_depend_on_the_working_directory(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    config = load_config({})
    assert Path(config.fonts.MAIN_FONT_PATH).is_absolute()
    assert Path(config.fonts.MAIN_FONT_PATH).is_file()
    assert Path(config.fonts.ICON_FONT_PATH).is_file()
    assert Path(config.fonts.MAIN_FONT_PATH).is_relative_to(PROJECT_ROOT)


def test_gif_path_is_configurable():
    config = load_config({"LCDSTATS_GIF_PATH": "/data/anim.gif"})
    assert config.visual.GIF_DEFAULT_PATH == "/data/anim.gif"


def test_missing_key_is_reported_in_warnings_outside_demo():
    assert any("API key" in note for note in load_config({"LCDSTATS_DEMO": "false"}).warnings())
    assert not any("API key" in note for note in load_config({"LCDSTATS_DEMO": "true"}).warnings())
