"""
Headless frame composition.

``compose_frame`` is the single place where a screen becomes pixels. The main loop, the
tests and the screenshot tooling all call it, so what is tested is what is displayed.
"""

from typing import Protocol

from PIL import Image, ImageDraw


class Drawable(Protocol):
    """Anything that can draw one frame: a single screen or the screen manager."""

    def draw(self, draw: ImageDraw.ImageDraw, image: Image.Image) -> None:
        """Draw onto ``image`` through ``draw``."""
        ...


def compose_frame(screen: Drawable, size: tuple[int, int] = (128, 128)) -> Image.Image:
    """
    Render a screen into an opaque RGB image of the given size.

    The screen draws onto a transparent RGBA canvas, which is then flattened over black.
    Display drivers receive the finished frame and never need to composite it again.
    """
    canvas = Image.new("RGBA", size, (0, 0, 0, 0))
    screen.draw(ImageDraw.Draw(canvas), canvas)
    background = Image.new("RGBA", size, (0, 0, 0, 255))
    background.alpha_composite(canvas)
    return background.convert("RGB")
