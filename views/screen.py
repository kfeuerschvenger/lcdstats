"""
Base screen class with shared utilities and resources.
"""

import time
from collections.abc import Callable, Hashable
from dataclasses import dataclass, field
from datetime import datetime

from PIL import Image, ImageDraw

from config.config import Config
from resource_manager import Font, ResourceManager
from utils.colors import Color, color_by_percent, color_by_temp


def local_now() -> datetime:
    """The current local time as an aware datetime."""
    return datetime.now().astimezone()


@dataclass(frozen=True)
class ScreenContext:
    """
    Everything a screen needs that is not data: configuration, resources and time.

    ``clock`` is monotonic seconds, used for animation and countdowns. ``now`` is the wall
    clock. Tests and capture tools replace both to render a screen at a fixed moment.
    """

    config: Config
    resources: ResourceManager
    clock: Callable[[], float] = time.monotonic
    now: Callable[[], datetime] = field(default=local_now)

    @classmethod
    def create(cls, config: Config, **overrides) -> "ScreenContext":
        """Build a context with a fresh resource manager."""
        return cls(config=config, resources=ResourceManager(config.fonts), **overrides)


class Screen:
    """Base class for screens in the application."""

    # A screen whose output never changes sets this so its frame is composed only once.
    STATIC = False

    def __init__(self, context: ScreenContext) -> None:
        """Initialize the screen with its context."""
        self.context = context
        self.config = context.config
        self.screen_width = context.config.hardware.SCREEN_WIDTH
        self.screen_height = context.config.hardware.SCREEN_HEIGHT
        self.DEFAULT_COLOR = context.config.visual.DEFAULT_COLOR

    def update(self, delta: float) -> None:
        """Advance animations by ``delta`` seconds. Screens that only show snapshots do nothing."""

    def draw(self, draw: ImageDraw.ImageDraw, image: Image.Image) -> None:
        """Draw the screen. This method should be overridden by subclasses."""

    def cache_key(self) -> Hashable | None:
        """
        Everything that changes what ``draw`` produces, as a hashable value.

        Two calls returning equal keys mean the two frames are identical, so the last one can
        be reused. None means "never reuse": the screen cannot say, for example because it
        animates. The default is a constant key for a screen that sets ``STATIC`` and None otherwise.
        The constant key is the class name only, so what a ``STATIC`` screen draws must not depend
        on instance state: two instances of one class are treated as identical.
        """
        return (type(self).__name__,) if self.STATIC else None

    # =============================================================================
    # FONT HELPERS
    # =============================================================================

    def get_font_small(self) -> Font:
        """Get small font."""
        return self.context.resources.get_font(self.config.fonts.FONT_SIZE_SMALL)

    def get_font_regular(self) -> Font:
        """Get regular font."""
        return self.context.resources.get_font(self.config.fonts.FONT_SIZE_REGULAR)

    def get_font_medium(self) -> Font:
        """Get medium font."""
        return self.context.resources.get_font(self.config.fonts.FONT_SIZE_MEDIUM)

    def get_icon_font(self) -> Font:
        """Get regular icon font."""
        return self.context.resources.get_icon_font(self.config.fonts.FONT_SIZE_LARGE)

    def get_icon_font_small(self) -> Font:
        """Get small icon font."""
        return self.context.resources.get_icon_font(self.config.fonts.FONT_SIZE_REGULAR)

    def get_icon_font_large(self) -> Font:
        """Get large icon font."""
        return self.context.resources.get_icon_font(self.config.fonts.FONT_SIZE_XLARGE)

    def get_icon(self, name: str) -> str:
        """Get icon character by name."""
        return self.context.resources.get_icon(name)

    # =============================================================================
    # COLOR HELPERS
    # =============================================================================

    @staticmethod
    def color_by_percent(p: float) -> Color:
        """Green for low fractions, red for high ones."""
        return color_by_percent(p)

    def color_by_temp(self, t: float) -> Color:
        """Colour for a temperature in Celsius, using the configured thresholds."""
        visual = self.config.visual
        return color_by_temp(t, visual.MIN_TEMP, visual.IDLE_TEMP, visual.MAX_TEMP)

    # =============================================================================
    # DRAWING HELPERS
    # =============================================================================

    def draw_icon(
        self,
        draw: ImageDraw.ImageDraw,
        icon_name: str,
        pos: tuple[int, int],
        color: Color,
        font: Font | None = None,
        shadow: bool = False,
        shadow_offset: tuple[int, int] = (1, 1),
    ) -> None:
        """Draw an icon at the specified position, optionally with a soft shadow."""
        if font is None:
            font = self.get_icon_font()

        icon_char = self.get_icon(icon_name)

        if shadow:
            shadow_pos = (pos[0] + shadow_offset[0], pos[1] + shadow_offset[1])
            shadow_color = (*color[:3], 60)
            draw.text(shadow_pos, icon_char, font=font, fill=shadow_color)

        draw.text(pos, icon_char, font=font, fill=color)

    def draw_horizontal_line(self, draw: ImageDraw.ImageDraw, y: int, color: Color | None = None) -> None:
        """Draw a horizontal line across the screen."""
        draw.line([(0, y), (self.screen_width, y)], fill=color or self.DEFAULT_COLOR)

    def clear_screen(self, draw: ImageDraw.ImageDraw) -> None:
        """Clear the screen with black color."""
        draw.rectangle((0, 0, self.screen_width, self.screen_height), outline=0, fill=0)

    @staticmethod
    def truncate_text(text: str, max_width: int, font: Font) -> str:
        """
        Truncate text with an ellipsis if it exceeds the maximum width.

        Args:
            text: Text to truncate
            max_width: Maximum width in pixels
            font: Font to use for measurement
        """
        if font.getlength(text) <= max_width:
            return text

        for i in range(len(text), 0, -1):
            truncated = text[:i] + "..."
            if font.getlength(truncated) <= max_width:
                return truncated

        return "..."
