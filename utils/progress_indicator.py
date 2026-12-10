"""
Progress indicator for long press visualization.
"""

from PIL import Image, ImageDraw

from config.config import VisualConfig


class ProgressIndicator(object):
    """Draws a circular progress indicator with a glow effect and dynamic border color."""

    _MIN_DRAW_TIME = 0.2
    _FULL_CIRCLE = 360
    _START_ANGLE = -90
    _GLOW_ALPHA_BASE = 60
    _BORDER_ALPHA = 200
    _FINAL_ARC_ALPHA = 255

    def __init__(self, visual: VisualConfig | None = None, dynamic_border: bool = True) -> None:
        """Initialize the indicator from the visual configuration."""
        visual = visual or VisualConfig()
        self.outer_radius = visual.PROGRESS_OUTER_RADIUS
        self.inner_radius = visual.PROGRESS_INNER_RADIUS
        self.margin = visual.PROGRESS_MARGIN
        self.outline_width = visual.PROGRESS_OUTLINE_WIDTH
        self.glow_steps = visual.PROGRESS_GLOW_STEPS
        self.bg_color = visual.PROGRESS_BG_COLOR
        self.start_color = visual.PROGRESS_START_COLOR
        self.end_color = visual.PROGRESS_END_COLOR
        self.dynamic_border = dynamic_border

    def draw(self, base_image: Image.Image, elapsed_time: float, max_time: float) -> None:
        """Draw the progress indicator on the base image, in its bottom-right corner."""
        if not self._MIN_DRAW_TIME < elapsed_time < max_time:
            return

        progress = elapsed_time / max_time
        w, h = base_image.size
        x = w - self.outer_radius - self.margin
        y = h - self.outer_radius - self.margin

        overlay = Image.new("RGBA", base_image.size, (0, 0, 0, 0))
        draw = ImageDraw.Draw(overlay)

        self._draw_background(draw, x, y)
        self._draw_progress(draw, x, y, progress)
        self._draw_border(draw, x, y, progress)

        base_image.alpha_composite(overlay)

    def _draw_background(self, draw: ImageDraw.ImageDraw, x: int, y: int) -> None:
        """Draw the background circle."""
        r = self.outer_radius
        draw.ellipse((x - r, y - r, x + r, y + r), fill=self.bg_color)

    @staticmethod
    def _interpolate_color(start: tuple[int, ...], end: tuple[int, ...], t: float) -> tuple[int, ...]:
        """Linear interpolation between two RGB colors."""
        return tuple(int(s + (e - s) * t) for s, e in zip(start, end, strict=True))

    def _draw_progress(self, draw: ImageDraw.ImageDraw, x: int, y: int, progress: float) -> None:
        """Draw the progress arc with a glow effect."""
        r = self.inner_radius
        box = (x - r, y - r, x + r, y + r)
        end_angle = self._START_ANGLE + (self._FULL_CIRCLE * progress)
        color = self._interpolate_color(self.start_color, self.end_color, progress)

        for i in range(self.glow_steps, 0, -1):
            alpha = int(self._GLOW_ALPHA_BASE * (i / self.glow_steps))
            draw.arc(box, self._START_ANGLE, end_angle, fill=(*color, alpha), width=self.outline_width + i)

        draw.arc(
            box, self._START_ANGLE, end_angle, fill=(*color, self._FINAL_ARC_ALPHA), width=self.outline_width
        )

    def _draw_border(self, draw: ImageDraw.ImageDraw, x: int, y: int, progress: float) -> None:
        """Draw the border ring with a dynamic color."""
        r = self.inner_radius
        box = (x - r, y - r, x + r, y + r)
        color = (
            self._interpolate_color(self.start_color, self.end_color, progress)
            if self.dynamic_border
            else self.start_color
        )
        draw.arc(box, 0, self._FULL_CIRCLE, fill=(*color, self._BORDER_ALPHA), width=1)
