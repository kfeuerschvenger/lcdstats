"""
Central configuration for the LCD Stats application.

``load_config`` builds an immutable ``Config`` from an environment mapping, so
tests and tools never depend on ``os.environ``. A malformed value falls back to
its default and is reported through ``Config.warnings`` instead of raising.
"""

import os
import platform
from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path

from logger import get_logger

logger = get_logger("Configuration")

# Assets are resolved from the source tree, never from the working directory.
PROJECT_ROOT = Path(__file__).resolve().parent.parent

PLACEHOLDER_API_KEY = "YOUR_API_KEY_HERE"
DISPLAY_MODES = ("auto", "window", "esp32", "raspberry")

Color3 = tuple[int, int, int]
Color4 = tuple[int, int, int, int]

# =============================================================================
# CONFIGURATION SECTIONS
# =============================================================================


@dataclass(frozen=True)
class HardwareConfig:
    """Pins and panel geometry for the Raspberry Pi display (BCM numbering)."""

    BUTTON_PIN: int = 18

    SCREEN_WIDTH: int = 128
    SCREEN_HEIGHT: int = 128
    SCREEN_ROTATE: int = 0

    SPI_BUS: int = 0
    SPI_DEVICE: int = 0
    DC_PIN: int = 25
    RST_PIN: int = 24
    CS_PIN: int = 5


@dataclass(frozen=True)
class AppConfig:
    """Application behavior."""

    FPS: int = 30
    LONG_PRESS_THRESHOLD: float = 3.0  # seconds
    DEBOUNCE_SECONDS: float = 0.03
    STARTING_SCREEN_INDEX: int = 0
    DATA_UPDATE_INTERVAL: float = 1.0  # seconds between metric samples
    HEAVY_GATHER_INTERVAL: float = 300.0  # seconds between public IP lookups


@dataclass(frozen=True)
class APIConfig:
    """External API settings. The key never appears in repr output or logs."""

    WEATHER_API_URL: str = "https://api.weatherapi.com/v1/current.json"
    WEATHER_API_KEY: str = field(default=PLACEHOLDER_API_KEY, repr=False)
    WEATHER_LOCATION: str = "37.239541, -115.812265"
    WEATHER_UPDATE_INTERVAL: float = 900.0  # seconds
    WEATHER_RETRY_INTERVAL: float = 60.0  # seconds after a failed request
    WEATHER_TIMEOUT: float = 10.0  # seconds

    PUBLIC_IP_ENABLED: bool = True
    PUBLIC_IP_URL: str = "https://ifconfig.me/ip"
    PUBLIC_IP_TIMEOUT: float = 5.0  # seconds
    PUBLIC_IP_RETRY_INTERVAL: float = 60.0  # seconds after a failed lookup

    @property
    def weather_configured(self) -> bool:
        """True when a real API key and a location are set."""
        return (
            bool(self.WEATHER_API_KEY)
            and self.WEATHER_API_KEY != PLACEHOLDER_API_KEY
            and bool(self.WEATHER_LOCATION)
        )


@dataclass(frozen=True)
class DockerConfig:
    """Docker monitoring."""

    CONTAINER_UPDATE_INTERVAL: float = 5.0  # seconds
    MAX_VISIBLE_CONTAINERS: int = 5
    PAGE_SECONDS: float = 4.0  # time each page of containers stays on screen
    SCROLL_SPEED: float = 10.0  # retained until the views stop using it


@dataclass(frozen=True)
class DisplayConfig:
    """Tkinter window and ESP32 settings."""

    SCALE_FACTOR: int = 1  # 1 = real size, 2 = double size
    BACKGROUND_COLOR: str = "#FFFFFF"
    CLEAR_COLOR: Color3 = (0, 0, 0)

    ESP32_PORT: int = 8080
    ESP32_CHUNK_SIZE: int = 4096
    ESP32_RECONNECT_INDEFINITELY: bool = True


@dataclass(frozen=True)
class VisualConfig:
    """Visual styling."""

    DEFAULT_COLOR: Color4 = (255, 255, 255, 255)

    MIN_TEMP: float = 40.0
    IDLE_TEMP: float = 50.0
    MAX_TEMP: float = 80.0

    PROGRESS_OUTER_RADIUS: int = 12
    PROGRESS_INNER_RADIUS: int = 8
    PROGRESS_MARGIN: int = 10
    PROGRESS_OUTLINE_WIDTH: int = 2
    PROGRESS_GLOW_STEPS: int = 3
    PROGRESS_BG_COLOR: Color4 = (30, 30, 30, 100)
    PROGRESS_START_COLOR: Color3 = (255, 0, 0)
    PROGRESS_END_COLOR: Color3 = (0, 255, 0)

    # The animation shown on the fourth screen. A missing file is not an error.
    GIF_DEFAULT_PATH: str = str(PROJECT_ROOT / "resources" / "duck.gif")
    GIF_DEFAULT_FRAME_DURATION_MS: int = 100


@dataclass(frozen=True)
class FontConfig:
    """Font paths and sizes."""

    MAIN_FONT_PATH: str = str(PROJECT_ROOT / "fonts" / "PixelOperator.ttf")
    ICON_FONT_PATH: str = str(PROJECT_ROOT / "fonts" / "lineawesome-webfont.ttf")

    FONT_SIZE_SMALL: int = 12
    FONT_SIZE_REGULAR: int = 14
    FONT_SIZE_MEDIUM: int = 16
    FONT_SIZE_LARGE: int = 18
    FONT_SIZE_XLARGE: int = 32


@dataclass(frozen=True)
class RuntimeConfig:
    """How the process runs: where it draws and whether its data is simulated."""

    DISPLAY_MODE: str = "auto"
    ESP32_HOST: str = ""
    DEMO: bool = False  # True means every provider returns simulated data


@dataclass(frozen=True)
class Config:
    """The whole configuration, immutable once built."""

    hardware: HardwareConfig = field(default_factory=HardwareConfig)
    app: AppConfig = field(default_factory=AppConfig)
    api: APIConfig = field(default_factory=APIConfig)
    docker: DockerConfig = field(default_factory=DockerConfig)
    display: DisplayConfig = field(default_factory=DisplayConfig)
    visual: VisualConfig = field(default_factory=VisualConfig)
    fonts: FontConfig = field(default_factory=FontConfig)
    runtime: RuntimeConfig = field(default_factory=RuntimeConfig)
    problems: tuple[str, ...] = ()

    def warnings(self) -> list[str]:
        """Human readable notes about settings that disable features."""
        notes = list(self.problems)
        if not self.runtime.DEMO and not self.api.weather_configured:
            notes.append("Weather API key not configured, the weather screen will show a hint")
        return notes


# =============================================================================
# ENVIRONMENT PARSING
# =============================================================================

_TRUE = {"1", "true", "yes", "on"}
_FALSE = {"0", "false", "no", "off"}


def _text(env: Mapping[str, str], key: str, default: str) -> str:
    """Return a non-empty string, empty values (as passed by docker-compose) mean the default."""
    value = env.get(key)
    return value.strip() if value and value.strip() else default


def _number(env, key, default, cast, problems, minimum=None):
    """Parse a number, recording a problem and using the default when it is malformed."""
    raw = env.get(key)
    if raw is None or not raw.strip():
        return default
    try:
        value = cast(raw.strip())
    except ValueError:
        problems.append(f"{key}={raw!r} is not a valid number, using {default}")
        return default
    if minimum is not None and value < minimum:
        problems.append(f"{key}={raw!r} is below {minimum}, using {default}")
        return default
    return value


def _flag(env: Mapping[str, str], key: str, default: bool, problems: list[str]) -> bool:
    """Parse a boolean flag."""
    raw = env.get(key)
    if raw is None or not raw.strip():
        return default
    value = raw.strip().lower()
    if value in _TRUE:
        return True
    if value in _FALSE:
        return False
    problems.append(f"{key}={raw!r} is not a boolean, using {default}")
    return default


def is_raspberry_pi() -> bool:
    """True on ARM Linux, which is where the SPI display can be attached."""
    if platform.system() != "Linux":
        return False
    return platform.uname().machine.startswith(("arm", "aarch", "rpi"))


def _default_demo() -> bool:
    """Real metrics need /proc, so only Linux defaults to real data."""
    return platform.system() != "Linux"


def load_config(env: Mapping[str, str] | None = None) -> Config:
    """
    Build the configuration from an environment mapping.

    Recognised variables: DISPLAY_MODE, ESP32_HOST, ESP32_PORT, LCDSTATS_DEMO,
    LCDSTATS_PUBLIC_IP, LCDSTATS_GIF_PATH, WEATHER_API_KEY, WEATHER_LOCATION and
    WEATHER_UPDATE_INTERVAL. The legacy IS_RASPBERRY is honored when LCDSTATS_DEMO
    is unset: IS_RASPBERRY=true means real data.
    """
    env = os.environ if env is None else env
    problems: list[str] = []

    mode = _text(env, "DISPLAY_MODE", "auto").lower()
    if mode not in DISPLAY_MODES:
        problems.append(f"DISPLAY_MODE={mode!r} is not one of {', '.join(DISPLAY_MODES)}, using auto")
        mode = "auto"

    if _text(env, "LCDSTATS_DEMO", ""):
        demo = _flag(env, "LCDSTATS_DEMO", _default_demo(), problems)
    elif _text(env, "IS_RASPBERRY", ""):
        demo = not _flag(env, "IS_RASPBERRY", False, problems)
    else:
        demo = _default_demo()

    api = APIConfig(
        WEATHER_API_KEY=_text(env, "WEATHER_API_KEY", PLACEHOLDER_API_KEY),
        WEATHER_LOCATION=_text(env, "WEATHER_LOCATION", APIConfig.WEATHER_LOCATION),
        WEATHER_UPDATE_INTERVAL=_number(
            env, "WEATHER_UPDATE_INTERVAL", APIConfig.WEATHER_UPDATE_INTERVAL, float, problems, minimum=60.0
        ),
        PUBLIC_IP_ENABLED=_flag(env, "LCDSTATS_PUBLIC_IP", True, problems),
    )

    display = DisplayConfig(ESP32_PORT=_number(env, "ESP32_PORT", DisplayConfig.ESP32_PORT, int, problems, 1))

    gif_path = _text(env, "LCDSTATS_GIF_PATH", VisualConfig.GIF_DEFAULT_PATH)
    visual = VisualConfig(GIF_DEFAULT_PATH=gif_path)

    return Config(
        api=api,
        display=display,
        visual=visual,
        runtime=RuntimeConfig(DISPLAY_MODE=mode, ESP32_HOST=_text(env, "ESP32_HOST", ""), DEMO=demo),
        problems=tuple(problems),
    )


# =============================================================================
# COMPATIBILITY SINGLETONS
# =============================================================================
# Modules that still import these names get a config built from the process
# environment. New code receives a Config instead.

_DEFAULT = load_config(os.environ)
hardware = _DEFAULT.hardware
app = _DEFAULT.app
api = _DEFAULT.api
docker = _DEFAULT.docker
display = _DEFAULT.display
visual = _DEFAULT.visual
fonts = _DEFAULT.fonts
