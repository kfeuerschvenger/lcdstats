"""
Fourth screen for displaying an animated GIF.
"""

from collections.abc import Hashable
from pathlib import Path

from PIL import Image, ImageDraw, ImageSequence

from logger import get_logger
from utils.colors import Color
from views.screen import Screen, ScreenContext

logger = get_logger("FourthScreen")

MIN_FRAME_SECONDS = 0.02
PLACEHOLDER_BORDER: Color = (70, 70, 70, 255)
PLACEHOLDER_TEXT: Color = (150, 150, 150, 255)


class FourthScreen(Screen):
    """
    Plays an animated GIF full screen.

    The file is optional. When it is missing or unreadable the screen shows a simple
    placeholder and says so once in the log, never once per frame.
    """

    RESIZE_METHOD = Image.Resampling.NEAREST

    def __init__(self, context: ScreenContext, gif_path: str | None = None) -> None:
        """Load the animation from ``gif_path``, by default the configured path."""
        super().__init__(context)
        self.gif_path = Path(gif_path or self.config.visual.GIF_DEFAULT_PATH)

        self.frames: list[Image.Image] = []
        self.durations: list[float] = []
        self.current_frame_index = 0
        self._elapsed = 0.0
        self.font = self.get_font_regular()
        self.font_small = self.get_font_small()

        self.load_gif()

    def load_gif(self) -> None:
        """Load the GIF file and prepare the frames. A missing file leaves the placeholder."""
        if not self.gif_path.is_file():
            logger.warning("Animation not found at %s, showing a placeholder", self.gif_path)
            return

        default_ms = self.config.visual.GIF_DEFAULT_FRAME_DURATION_MS
        size = (self.screen_width, self.screen_height)
        try:
            with Image.open(self.gif_path) as gif:
                for frame in ImageSequence.Iterator(gif):
                    self.frames.append(frame.convert("RGBA").resize(size, self.RESIZE_METHOD))
                    duration_ms = frame.info.get("duration") or default_ms
                    self.durations.append(max(MIN_FRAME_SECONDS, duration_ms / 1000))
        except (OSError, SyntaxError, ValueError) as error:
            logger.warning("Could not read the animation %s: %s, showing a placeholder", self.gif_path, error)
            self.frames.clear()
            self.durations.clear()
            return

        logger.info("Animation loaded: %s frames from %s", len(self.frames), self.gif_path.name)

    def update(self, delta: float) -> None:
        """Advance the animation by ``delta`` seconds, skipping frames if the loop ran slowly."""
        if len(self.frames) < 2:
            return

        self._elapsed += delta
        for _ in range(len(self.frames)):
            duration = self.durations[self.current_frame_index]
            if self._elapsed < duration:
                break
            self._elapsed -= duration
            self.current_frame_index = (self.current_frame_index + 1) % len(self.frames)
        else:
            self._elapsed = 0.0

    def cache_key(self) -> Hashable | None:
        """The GIF frame on show: a frame lasts several loop iterations and looks the same in each."""
        if len(self.frames) < 2:
            return "static"
        return self.current_frame_index

    def draw(self, draw: ImageDraw.ImageDraw, image: Image.Image) -> None:
        """Draw the current GIF frame, or the placeholder."""
        if not self.frames:
            self._draw_placeholder(draw)
            return
        image.paste(self.frames[self.current_frame_index], (0, 0))

    def _draw_placeholder(self, draw: ImageDraw.ImageDraw) -> None:
        """Draw a bordered box with a short message."""
        self.clear_screen(draw)
        draw.rectangle((4, 4, self.screen_width - 5, self.screen_height - 5), outline=PLACEHOLDER_BORDER)
        draw.text((24, 48), "No animation", font=self.font, fill=PLACEHOLDER_TEXT)
        name = self.truncate_text(self.gif_path.name, self.screen_width - 24, self.font_small)
        draw.text((12, 68), name, font=self.font_small, fill=PLACEHOLDER_BORDER)
