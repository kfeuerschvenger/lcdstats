"""
The hero animation: a real run of the ``ScreenManager`` driven by a simulated button.

The script presses the button through the same ``InputHandler`` state machine the hardware
uses, on a clock the capture advances one frame at a time. Nothing sleeps, so a capture
takes seconds and every run produces the same frames.
"""

import os
import shutil
import subprocess
import tempfile
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path

from PIL import Image

from input_handler import InputHandler
from rendering import FrameCache
from screen_manager import ScreenManager
from tools.showcase.bezel import LcdFrame
from tools.showcase.rig import Rig, ShowcaseError
from tools.showcase.stills import upscale

HERO_BACKGROUND = (22, 27, 35)
MAX_GIF_BYTES = 8 * 1024 * 1024
TAIL_LINES = 12


@dataclass(frozen=True)
class Step:
    """Hold the button down, or leave it up, for a number of seconds."""

    seconds: float
    held: bool = False


# A short press registers on release. A press released before the long press threshold counts as
# a short press too, so the ring that ends the script also carries the display back to screen one
# and the animation loops without a jump.
SHORT_PRESS = Step(0.2, held=True)
HERO_SCRIPT = (
    # System screen
    Step(1.8),
    # Weather
    SHORT_PRESS,
    Step(1.8),
    # Docker, long enough for both pages
    SHORT_PRESS,
    Step(6.0),
    # The duck, two dance loops
    SHORT_PRESS,
    Step(2.0),
    # Long press: the ring fills and the button is released before it completes
    Step(2.4, held=True),
    # Back on the system screen
    Step(0.4),
)


class SimulatedButton:
    """The button state the input handler polls each frame."""

    def __init__(self) -> None:
        """Start released."""
        self.down = False

    def __call__(self) -> bool:
        """Whether the button is down."""
        return self.down


def build_manager(rig: Rig, button: SimulatedButton) -> ScreenManager:
    """A screen manager whose input is the simulated button and whose time is the rig clock."""
    handler = InputHandler(rig.config.app, rig.config.hardware, clock=rig.clock, button_reader=button)
    return ScreenManager(rig.screens, handler, app=rig.config.app, visual=rig.config.visual)


def hero_frames(rig: Rig, frame: LcdFrame, script: tuple[Step, ...] = HERO_SCRIPT) -> Iterator[Image.Image]:
    """Yield one framed image per application frame, at the application frame rate."""
    fps = rig.config.app.FPS
    size = (rig.config.hardware.SCREEN_WIDTH, rig.config.hardware.SCREEN_HEIGHT)
    button = SimulatedButton()
    manager = build_manager(rig, button)
    cache = FrameCache()
    framed: Image.Image | None = None
    for step in script:
        button.down = step.held
        for _ in range(round(step.seconds * fps)):
            rig.clock.advance(1 / fps)
            manager.update(1 / fps)
            image, changed = cache.compose(manager, size)
            if changed or framed is None:
                framed = frame.render(upscale(image)).convert("RGB")
            yield framed


def write_frames(frames: Iterator[Image.Image], directory: Path) -> int:
    """Save the frames as a numbered PNG sequence and return how many there are."""
    count = 0
    for count, image in enumerate(frames, start=1):
        image.save(directory / f"frame{count:04d}.png", compress_level=1)
    return count


def find_ffmpeg() -> str:
    """The ffmpeg binary from the ``FFMPEG`` variable, or the one on the PATH."""
    path = os.environ.get("FFMPEG") or shutil.which("ffmpeg")
    if not path:
        raise ShowcaseError("ffmpeg not found: set the FFMPEG environment variable to its path")
    return path


def run_ffmpeg(ffmpeg: str, *args: str) -> None:
    """Run ffmpeg quietly and raise ``ShowcaseError`` with the end of its log if it fails."""
    command = [ffmpeg, "-y", "-hide_banner", "-loglevel", "error", *args]
    try:
        subprocess.run(command, check=True, capture_output=True, text=True)
    except (subprocess.CalledProcessError, OSError) as error:
        detail = getattr(error, "stderr", "") or str(error)
        tail = "\n".join(detail.strip().splitlines()[-TAIL_LINES:])
        raise ShowcaseError(f"ffmpeg failed: {tail}") from error


def encode_gif(ffmpeg: str, frames: Path, fps: int, target: Path) -> None:
    """
    Two passes: a palette built from the whole clip, then the clip mapped onto it.

    The only filters are palettegen and paletteuse, so no pixel is resampled.
    """
    source = ("-framerate", str(fps), "-i", str(frames / "frame%04d.png"))
    palette = frames / "palette.png"
    run_ffmpeg(ffmpeg, *source, "-vf", "palettegen=max_colors=256:stats_mode=diff", str(palette))
    run_ffmpeg(
        ffmpeg,
        *source,
        "-i",
        str(palette),
        "-lavfi",
        "paletteuse=dither=bayer:bayer_scale=5:diff_mode=rectangle",
        "-loop",
        "0",
        str(target),
    )
    size = target.stat().st_size
    if size > MAX_GIF_BYTES:
        raise ShowcaseError(f"{target.name} is {size} bytes, over the {MAX_GIF_BYTES} byte limit")


def encode_mp4(ffmpeg: str, frames: Path, fps: int, target: Path) -> None:
    """H.264 in yuv420p at a high quality, so the pixel edges stay clean."""
    run_ffmpeg(
        ffmpeg,
        "-framerate",
        str(fps),
        "-i",
        str(frames / "frame%04d.png"),
        "-c:v",
        "libx264",
        "-preset",
        "slow",
        "-crf",
        "12",
        "-tune",
        "animation",
        "-pix_fmt",
        "yuv420p",
        "-r",
        str(fps),
        "-movflags",
        "+faststart",
        str(target),
    )


def capture_hero(rig: Rig, out_dir: Path, ffmpeg: str) -> list[Path]:
    """Render the hero run and encode ``hero.gif`` and ``hero.mp4`` into ``out_dir``."""
    out_dir.mkdir(parents=True, exist_ok=True)
    fps = rig.config.app.FPS
    with tempfile.TemporaryDirectory(prefix="lcdstats-hero-") as workdir:
        frames = Path(workdir)
        write_frames(hero_frames(rig, LcdFrame(HERO_BACKGROUND)), frames)
        gif, mp4 = out_dir / "hero.gif", out_dir / "hero.mp4"
        encode_gif(ffmpeg, frames, fps, gif)
        encode_mp4(ffmpeg, frames, fps, mp4)
    return [gif, mp4]
