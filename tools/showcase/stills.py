"""The four still captures, one per screen, raw and framed."""

from pathlib import Path

from PIL import Image

from rendering import compose_frame
from tools.showcase.bezel import SCREEN_SIZE, LcdFrame
from tools.showcase.rig import DOCKER, DUCK, SYSTEM, WEATHER, Rig
from views.fourth_screen import FourthScreen

# The frame of the duck animation with the clearest pose
DUCK_STILL_FRAME = 2

SCREEN_SLUGS = {"system": SYSTEM, "weather": WEATHER, "docker": DOCKER, "duck": DUCK}


def upscale(frame: Image.Image) -> Image.Image:
    """Enlarge a 128x128 frame to 512x512 with nearest neighbour, so every LCD pixel stays a square."""
    return frame.resize((SCREEN_SIZE, SCREEN_SIZE), Image.Resampling.NEAREST)


def render_screen(rig: Rig, slug: str) -> Image.Image:
    """Compose one screen at the rig's fixed moment and return it at 512x512."""
    screen = rig.screens[SCREEN_SLUGS[slug]]
    if isinstance(screen, FourthScreen):
        screen.current_frame_index = min(DUCK_STILL_FRAME, max(0, len(screen.frames) - 1))
    size = (rig.config.hardware.SCREEN_WIDTH, rig.config.hardware.SCREEN_HEIGHT)
    return upscale(compose_frame(screen, size))


def capture_still(rig: Rig, slug: str, out_dir: Path, frame: LcdFrame) -> list[Path]:
    """Write ``<slug>.png`` and ``<slug>-framed.png`` and return their paths."""
    out_dir.mkdir(parents=True, exist_ok=True)
    screen = render_screen(rig, slug)
    raw = out_dir / f"{slug}.png"
    framed = out_dir / f"{slug}-framed.png"
    screen.save(raw, optimize=True)
    frame.render(screen).save(framed, optimize=True)
    return [raw, framed]
