"""RGB565 packing shared by every display driver."""

import numpy as np
from PIL import Image


def rgb888_to_rgb565(r: int, g: int, b: int) -> int:
    """Convert one 24-bit colour to a 16-bit RGB565 value."""
    return ((r & 0xF8) << 8) | ((g & 0xFC) << 3) | (b >> 3)


def pack_rgb565(image: Image.Image, size: tuple[int, int] | None = None) -> np.ndarray:
    """
    Convert an image to an array of RGB565 values with shape (height, width).

    Transparent pixels are composited over black. The image is resized to ``size``
    (width, height) when it is not already that size.
    """
    if image.mode in ("RGBA", "LA", "P"):
        image = image.convert("RGBA")
        background = Image.new("RGBA", image.size, (0, 0, 0, 255))
        image = Image.alpha_composite(background, image)
    rgb = image.convert("RGB")
    if size is not None and rgb.size != size:
        rgb = rgb.resize(size)

    pixels = np.asarray(rgb, dtype=np.uint16)
    red = (pixels[:, :, 0] & 0xF8) << 8
    green = (pixels[:, :, 1] & 0xFC) << 3
    blue = (pixels[:, :, 2] & 0xF8) >> 3
    return red | green | blue


def rgb565_to_bytes(values: np.ndarray, big_endian: bool = False) -> bytes:
    """Serialize RGB565 values with an explicit byte order, whatever the host uses."""
    return values.astype(">u2" if big_endian else "<u2").tobytes()
