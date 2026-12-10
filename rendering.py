"""
Headless frame composition.

``compose_frame`` is the single place where a screen becomes pixels. The main loop, the
tests and the screenshot tooling all call it, so what is tested is what is displayed.
"""

from collections.abc import Hashable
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


class FrameCache(object):
    """
    Reuses the last composed frame while the screen reports the same ``cache_key``.

    A screen without a ``cache_key``, or one that returns None, is composed every time.
    """

    def __init__(self) -> None:
        """Create an empty cache."""
        self._key: Hashable | None = None
        self._size: tuple[int, int] | None = None
        self._frame: Image.Image | None = None

    def compose(self, screen: Drawable, size: tuple[int, int] = (128, 128)) -> tuple[Image.Image, bool]:
        """Return the frame and whether it differs from the one returned by the previous call."""
        key_of = getattr(screen, "cache_key", None)
        key = key_of() if key_of else None
        if key is not None and self._frame is not None and key == self._key and size == self._size:
            return self._frame, False
        frame = compose_frame(screen, size)
        self._key, self._size, self._frame = key, size, frame
        return frame, True
