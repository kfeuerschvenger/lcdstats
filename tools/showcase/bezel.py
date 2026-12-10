"""
The LCD module drawn around a screen capture.

A black 3D printed case with a recessed glass, four screws and the edge of the module PCB
with its pin header showing underneath. Everything is drawn with Pillow in the project
palette, so the frame needs no asset file and stays crisp at any scale.
"""

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

SCREEN_SIZE = 512

DUCK_YELLOW = (255, 210, 63)
PHOSPHOR_GREEN = (57, 255, 106)
LCD_BLACK = (14, 17, 22)
INFO_BLUE = (33, 150, 243)

CASE_TOP = (30, 35, 43)
CASE_BOTTOM = (10, 12, 16)
CASE_EDGE_LIGHT = (62, 70, 82)
CASE_EDGE_DARK = (4, 5, 7)
PCB = (14, 36, 62)
PCB_EDGE = (33, 96, 160)

MARGIN = 44
PAD = 44
CASE_SIZE = SCREEN_SIZE + 2 * MARGIN
PCB_DROP = 54
RADIUS = 30
GLASS_LIP = 10

Color = tuple[int, int, int]


def canvas_size() -> tuple[int, int]:
    """Width and height of a framed capture."""
    return CASE_SIZE + 2 * PAD, CASE_SIZE + PCB_DROP + 2 * PAD


def _vertical_gradient(size: tuple[int, int], top: Color, bottom: Color) -> Image.Image:
    """An RGB image fading from ``top`` to ``bottom``."""
    width, height = size
    ramp = np.linspace(0.0, 1.0, height)[:, None, None]
    pixels = np.array(top) * (1 - ramp) + np.array(bottom) * ramp
    return Image.fromarray(np.broadcast_to(pixels, (height, width, 3)).astype(np.uint8), "RGB")


def _shadow(size: tuple[int, int], box: tuple[int, int, int, int]) -> Image.Image:
    """A soft drop shadow under the case and the PCB."""
    layer = Image.new("RGBA", size, (0, 0, 0, 0))
    x0, y0, x1, y1 = box
    ImageDraw.Draw(layer).rounded_rectangle((x0, y0 + 14, x1, y1 + 14), RADIUS, fill=(0, 0, 0, 170))
    return layer.filter(ImageFilter.GaussianBlur(16))


def _draw_pcb(draw: ImageDraw.ImageDraw, case_left: int, case_bottom: int) -> None:
    """The lower edge of the module PCB with its pin header, partly behind the case."""
    left, right = case_left + 26, case_left + CASE_SIZE - 26
    top, bottom = case_bottom - 24, case_bottom + PCB_DROP - PAD // 2 - 8
    draw.rounded_rectangle((left, top, right, bottom), 10, fill=PCB, outline=PCB_EDGE, width=2)
    draw.line((left + 12, bottom - 2, right - 12, bottom - 2), fill=INFO_BLUE, width=1)
    pitch = (right - left - 80) / 7
    for pin in range(8):
        cx = round(left + 40 + pin * pitch)
        cy = case_bottom + 12
        draw.ellipse((cx - 8, cy - 8, cx + 8, cy + 8), fill=DUCK_YELLOW)
        draw.ellipse((cx - 4, cy - 4, cx + 4, cy + 4), fill=LCD_BLACK)
    draw.ellipse((right - 30, bottom - 20, right - 18, bottom - 8), fill=PHOSPHOR_GREEN)


def _draw_case(layer: Image.Image, origin: tuple[int, int]) -> None:
    """The case body: gradient fill, bevel and four screws."""
    x, y = origin
    mask = Image.new("L", (CASE_SIZE, CASE_SIZE), 0)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, CASE_SIZE - 1, CASE_SIZE - 1), RADIUS, fill=255)
    layer.paste(_vertical_gradient((CASE_SIZE, CASE_SIZE), CASE_TOP, CASE_BOTTOM), (x, y), mask)

    draw = ImageDraw.Draw(layer)
    box = (x, y, x + CASE_SIZE - 1, y + CASE_SIZE - 1)
    draw.rounded_rectangle(box, RADIUS, outline=CASE_EDGE_DARK, width=2)
    draw.arc((x + 2, y + 2, x + 2 * RADIUS, y + 2 * RADIUS), 180, 270, fill=CASE_EDGE_LIGHT, width=2)
    draw.line((x + RADIUS, y + 3, x + CASE_SIZE - RADIUS, y + 3), fill=CASE_EDGE_LIGHT, width=2)
    for sx in (x + 22, x + CASE_SIZE - 22):
        for sy in (y + 22, y + CASE_SIZE - 22):
            draw.ellipse((sx - 8, sy - 8, sx + 8, sy + 8), fill=(5, 6, 9), outline=(48, 55, 66), width=2)
            draw.line((sx - 4, sy - 4, sx + 4, sy + 4), fill=(86, 96, 110), width=2)


def _draw_recess(draw: ImageDraw.ImageDraw, origin: tuple[int, int]) -> None:
    """The recess the glass sits in, shadowed on its top and left like a real cut."""
    x, y = origin[0] + MARGIN, origin[1] + MARGIN
    box = (x - GLASS_LIP, y - GLASS_LIP, x + SCREEN_SIZE + GLASS_LIP - 1, y + SCREEN_SIZE + GLASS_LIP - 1)
    draw.rounded_rectangle(box, 6, fill=(3, 4, 6), outline=(0, 0, 0), width=2)
    draw.line((box[0] + 4, box[3], box[2] - 4, box[3]), fill=(44, 51, 61), width=2)
    draw.line((box[2], box[1] + 4, box[2], box[3] - 4), fill=(34, 40, 49), width=2)


def _glare() -> Image.Image:
    """A faint diagonal sheen across the glass."""
    axis = np.arange(SCREEN_SIZE)
    diagonal = (axis[:, None] + axis[None, :]) / (2 * SCREEN_SIZE)
    alpha = np.clip(1 - diagonal / 0.55, 0, 1) * 20
    pixels = np.dstack([np.full((SCREEN_SIZE, SCREEN_SIZE), 255)] * 3 + [alpha]).astype(np.uint8)
    return Image.fromarray(pixels, "RGBA")


class LcdFrame:
    """The module drawn once, ready to have any 512x512 capture placed in its glass."""

    def __init__(self, background: Color | None = None) -> None:
        """Draw the frame. ``background`` None keeps the canvas transparent, for stills."""
        width, height = canvas_size()
        origin = (PAD, PAD)
        base = Image.new("RGBA", (width, height), (*background, 255) if background else (0, 0, 0, 0))
        shadow_box = (PAD, PAD, PAD + CASE_SIZE, PAD + CASE_SIZE + PCB_DROP - 28)
        base.alpha_composite(_shadow((width, height), shadow_box))
        _draw_pcb(ImageDraw.Draw(base), origin[0], origin[1] + CASE_SIZE)
        _draw_case(base, origin)
        _draw_recess(ImageDraw.Draw(base), origin)
        self._template = base
        self._glass = (origin[0] + MARGIN, origin[1] + MARGIN)
        self._glare = _glare()

    def render(self, screen: Image.Image) -> Image.Image:
        """Return a copy of the frame with ``screen`` (512x512) behind the glass."""
        if screen.size != (SCREEN_SIZE, SCREEN_SIZE):
            raise ValueError(f"expected a {SCREEN_SIZE}px square, got {screen.size}")
        frame = self._template.copy()
        frame.paste(screen.convert("RGBA"), self._glass)
        glass = frame.crop((*self._glass, self._glass[0] + SCREEN_SIZE, self._glass[1] + SCREEN_SIZE))
        glass.alpha_composite(self._glare)
        frame.paste(glass, self._glass)
        return frame
