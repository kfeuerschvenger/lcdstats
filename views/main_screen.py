"""
Main screen for displaying system information.
"""

from collections.abc import Callable, Hashable
from dataclasses import dataclass

from PIL import Image, ImageDraw

from providers.models import MetricsProvider
from utils.colors import Color
from utils.formatting import (
    NOT_AVAILABLE,
    format_percent,
    format_temperature,
    format_timezone_clock,
    format_uptime,
)
from views.screen import Screen, ScreenContext

UNAVAILABLE_COLOR: Color = (150, 150, 150, 255)


@dataclass(frozen=True)
class IconConfig(object):
    """Configuration for icons on the screen."""

    position: tuple[int, int]
    has_effects: bool = True


class MainScreen(Screen):
    """Main screen class for displaying system information."""

    TEXT_SHADOW_OFFSET = (1, 1)
    LINE_Y_POSITIONS = (43, 85)

    ICON_CONFIG: dict[str, IconConfig] = {
        "temp": IconConfig((2, 3)),
        "mem": IconConfig((67, 3)),
        "disk": IconConfig((2, 23)),
        "cpu": IconConfig((67, 23)),
        "wifi": IconConfig((2, 45), False),
        "eth": IconConfig((2, 65), False),
        "uptime": IconConfig((2, 87), False),
        "time": IconConfig((2, 107), False),
    }

    TEXT_POSITIONS = {
        "temp": (19, 3),
        "mem": (87, 3),
        "disk": (19, 23),
        "cpu": (87, 23),
        "local_ip": (21, 45),
        "public_ip": (21, 65),
        "uptime": (21, 87),
        "time": (21, 107),
    }

    def __init__(self, context: ScreenContext, metrics: MetricsProvider) -> None:
        """Initialize the main screen. It only reads the latest metrics snapshot when drawing."""
        super().__init__(context)
        self.metrics = metrics
        self.font = self.get_font_medium()

    def draw(self, draw: ImageDraw.ImageDraw, image: Image.Image) -> None:
        """Draw the main screen with icons and text."""
        snapshot = self.metrics.snapshot()
        self.clear_screen(draw)

        values = {
            "temp": snapshot.temp_c,
            "mem": snapshot.mem,
            "disk": snapshot.disk,
            "cpu": snapshot.cpu,
        }
        colors: dict[str, Color] = {
            "temp": self._color(values["temp"], self.color_by_temp),
            "mem": self._color(values["mem"], self.color_by_percent),
            "disk": self._color(values["disk"], self.color_by_percent),
            "cpu": self._color(values["cpu"], self.color_by_percent),
        }
        texts = {
            "temp": format_temperature(snapshot.temp_c),
            "mem": format_percent(snapshot.mem),
            "disk": format_percent(snapshot.disk, 0),
            "cpu": format_percent(snapshot.cpu),
            "local_ip": snapshot.local_ip or NOT_AVAILABLE,
            "public_ip": snapshot.public_ip or NOT_AVAILABLE,
            "uptime": format_uptime(snapshot.uptime_seconds),
            "time": format_timezone_clock(self.context.now()),
        }

        for name, icon in self.ICON_CONFIG.items():
            color = colors.get(name, self.DEFAULT_COLOR)
            self.draw_icon(
                draw,
                name,
                icon.position,
                color,
                shadow=icon.has_effects,
                shadow_offset=self.TEXT_SHADOW_OFFSET,
            )

        for y in self.LINE_Y_POSITIONS:
            self.draw_horizontal_line(draw, y)

        for name in ("temp", "mem", "disk", "cpu"):
            draw.text(self.TEXT_POSITIONS[name], texts[name], font=self.font, fill=colors[name])

        for name in ("local_ip", "public_ip", "uptime", "time"):
            draw.text(self.TEXT_POSITIONS[name], texts[name], font=self.font, fill=self.DEFAULT_COLOR)

    def cache_key(self) -> Hashable:
        """The metrics snapshot and the clock text, the only inputs of ``draw``."""
        return (self.metrics.snapshot(), format_timezone_clock(self.context.now()))

    @staticmethod
    def _color(value: float | None, colorize: Callable[[float], Color]) -> Color:
        """Colour for a metric, grey when it is unavailable."""
        return UNAVAILABLE_COLOR if value is None else colorize(value)
