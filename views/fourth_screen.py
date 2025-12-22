"""
Fourth screen for displaying animated GIF.
"""
from PIL import Image, ImageDraw
import time

from views.screen import Screen
from config.config import visual
from logger import get_logger

logger = get_logger('FourthScreen')


class FourthScreen(Screen):
    """Fourth screen class for displaying animated GIF."""
    
    MILLISECONDS_IN_SECOND = 1000
    RESIZE_METHOD = Image.NEAREST

    def __init__(self, is_raspberry: bool, screen_width: int, screen_height: int):
        """Initialize the FourthScreen with the given parameters."""
        super().__init__(is_raspberry, screen_width, screen_height)

        self.gif_path = visual.GIF_DEFAULT_PATH

        self.frames = []
        self.durations = []
        self.current_frame_index = 0
        self.prev_frame_index = 0
        self.last_frame_time = time.time()
        self.draw_position = (0, 0)

        logger.info(f"Fourth screen initializing with GIF: {self.gif_path}")
        self.load_gif()

    def load_gif(self) -> None:
        """Load the GIF file and prepare the frames."""
        try:
            gif = Image.open(self.gif_path)
            logger.debug(f"Loading GIF from {self.gif_path}")
            
            frame_count = 0
            while True:
                try:
                    frame = gif.copy().convert("RGBA")
                    resized_frame = frame.resize(
                        (self.screen_width, self.screen_height),
                        self.RESIZE_METHOD
                    )
                    self.frames.append(resized_frame)
                    duration_ms = gif.info.get('duration', visual.GIF_DEFAULT_FRAME_DURATION_MS)
                    duration_s = duration_ms / self.MILLISECONDS_IN_SECOND
                    self.durations.append(duration_s)
                    frame_count += 1
                    gif.seek(gif.tell() + 1)
                except EOFError:
                    break

            if self.frames:
                frame_width, frame_height = self.frames[0].size
                self.draw_position = (
                    (self.screen_width - frame_width) // 2,
                    (self.screen_height - frame_height) // 2
                )
                logger.info(f"GIF loaded successfully: {frame_count} frames, avg duration {sum(self.durations)/len(self.durations):.2f}s")
            else:
                logger.error("No frames loaded from GIF")
                
        except FileNotFoundError:
            logger.error(f"GIF file not found: {self.gif_path}")
        except Exception as e:
            logger.error(f"Failed to load GIF: {e}")

    def update(self, delta: float) -> None:
        """Update the screen with the given delta time."""
        if not self.frames:
            return
            
        current_time = time.time()
        frame_duration = self.durations[self.current_frame_index]

        if current_time - self.last_frame_time >= frame_duration:
            self.prev_frame_index = self.current_frame_index
            self.current_frame_index = (self.current_frame_index + 1) % len(self.frames)
            self.last_frame_time = current_time
            logger.debug(f"Frame advanced to {self.current_frame_index}/{len(self.frames)}")

    def draw(self, draw: ImageDraw.ImageDraw, image: Image.Image) -> None:
        """Draw the fourth screen with the current GIF frame."""
        if not self.frames:
            logger.warning("No frames available to draw")
            return
            
        frame = self.frames[self.current_frame_index]
        prev_frame = self.frames[self.prev_frame_index]

        x, y = self.draw_position

        image.paste(prev_frame, (x, y), prev_frame.convert("L"))
        image.paste(frame, (x, y))