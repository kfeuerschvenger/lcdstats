"""
Resource manager for shared fonts and icons.
Centralizes loading and caching of common resources.
"""

from PIL import ImageFont

from config.config import FontConfig
from logger import get_logger

logger = get_logger("ResourceManager")

Font = ImageFont.FreeTypeFont | ImageFont.ImageFont

# Line Awesome code points, keyed by the names the screens use.
ICON_CODES: dict[str, str] = {
    # System icons
    "temp": chr(63339),
    "mem": chr(62776),
    "disk": chr(63426),
    "cpu": chr(62171),
    "wifi": chr(61931),
    "eth": chr(63382),
    "uptime": chr(62034),
    "time": chr(61463),
    # Weather icons
    "location": chr(61505),
    "humidity": chr(61507),
    "wind": chr(63278),
    "cloud": chr(61634),
    "thermometer": chr(62153),
    "clock": chr(61463),
    # Weather conditions - Day
    "sunny": chr(61829),
    "clear_day": chr(61829),
    "partly_cloudy_day": chr(63172),
    "cloudy": chr(61634),
    "rain_day": chr(63299),
    "rain_heavy": chr(63296),
    "snow": chr(62172),
    "sleet": chr(63291),
    "thunder": chr(61671),
    "thunder_light": chr(63322),
    "fog": chr(63327),
    # Weather conditions - Night
    "clear_night": chr(61830),
    "partly_cloudy_night": chr(63171),
    "rain_night": chr(63292),
    # Docker icons
    "docker": chr(61508),
    "running": chr(61452),
    "stopped": chr(61527),
    "paused": chr(61670),
    "warning": chr(61553),
    "unknown": chr(61736),
}


class ResourceManager(object):
    """Loads and caches fonts, and maps icon names to characters."""

    def __init__(self, fonts: FontConfig) -> None:
        """Create a manager for the fonts described by ``fonts``."""
        self._config = fonts
        self._fonts: dict[str, Font] = {}

    def get_font(self, size: int, font_path: str | None = None) -> Font:
        """
        Get a font with the specified size.

        Args:
            size: Font size in pixels
            font_path: Optional custom font path. Defaults to the main font.

        Returns:
            The loaded font, or Pillow's built-in font when the file cannot be loaded.
        """
        path = font_path or self._config.MAIN_FONT_PATH
        key = f"{path}:{size}"

        if key not in self._fonts:
            try:
                self._fonts[key] = ImageFont.truetype(path, size)
                logger.debug("Loaded font: %s (size %s)", path, size)
            except OSError as error:
                logger.warning(
                    "Could not load font %s size %s: %s, using the default font", path, size, error
                )
                self._fonts[key] = ImageFont.load_default(size=size)

        return self._fonts[key]

    def get_icon_font(self, size: int) -> Font:
        """Get the icon font with the specified size."""
        return self.get_font(size, self._config.ICON_FONT_PATH)

    @staticmethod
    def get_icon(name: str) -> str:
        """Get an icon character by name, a question mark when the name is unknown."""
        icon = ICON_CODES.get(name)
        if icon is None:
            logger.warning("Icon '%s' not found, using default", name)
            return ICON_CODES["unknown"]
        return icon

    @staticmethod
    def get_all_icons() -> dict[str, str]:
        """Get all available icon characters."""
        return dict(ICON_CODES)
