"""
Screen manager for handling screen switching and input.
"""

import threading
from collections.abc import Hashable

from PIL import Image, ImageDraw

from config.config import AppConfig, VisualConfig
from input_handler import InputHandler
from logger import get_logger
from utils.progress_indicator import ProgressIndicator
from views.screen import Screen

logger = get_logger("ScreenManager")


class ScreenManager:
    """Manages screen switching and rendering."""

    def __init__(
        self,
        screens: list[Screen],
        input_handler: InputHandler,
        app: AppConfig | None = None,
        visual: VisualConfig | None = None,
    ) -> None:
        """Initialize the ScreenManager with a list of screens and an input handler."""
        self.screens = screens
        self.input_handler = input_handler
        self._app = app or AppConfig()

        self.current_index = self._app.STARTING_SCREEN_INDEX
        self.device_on = True
        self.current_press_duration = 0.0
        self.current_screen = self.screens[self.current_index]

        # Requests from other threads (the ESP32 receiver) are applied on the render thread
        self._lock = threading.Lock()
        self._pending_next = 0

        self.progress_indicator = ProgressIndicator(visual)

        # The current screen's pixels, kept while a press is in progress: (key, canvas)
        self._base: tuple[Hashable, Image.Image] | None = None

        logger.info("Screen manager initialized with %s screens", len(screens))
        logger.info("Starting on screen %s", self.current_index + 1)

    def request_next_screen(self) -> None:
        """Ask for the next screen from any thread. It takes effect on the next update."""
        with self._lock:
            self._pending_next += 1

    def update(self, delta: float) -> None:
        """Handle input events and advance the visible screen."""
        self.input_handler.update()
        self.current_press_duration = self.input_handler.get_current_press_duration()

        if self.input_handler.was_long_press():
            self.toggle_device_state()

        if self.input_handler.was_button_pressed():
            self.handle_button_press()

        with self._lock:
            pending, self._pending_next = self._pending_next, 0
        for _ in range(pending):
            self.handle_button_press()

        self.current_screen = self.screens[self.current_index]
        if self.device_on:
            self.current_screen.update(delta)

    def draw(self, draw: ImageDraw.ImageDraw, image: Image.Image) -> None:
        """Draw the current screen, or black when the display is off."""
        if not self.device_on:
            draw.rectangle(
                (0, 0, self.current_screen.screen_width, self.current_screen.screen_height), fill="black"
            )
            return

        self._draw_screen(draw, image)
        self.progress_indicator.draw(
            base_image=image,
            elapsed_time=self.current_press_duration,
            max_time=self._app.LONG_PRESS_THRESHOLD,
        )

    def _draw_screen(self, draw: ImageDraw.ImageDraw, image: Image.Image) -> None:
        """
        Draw the current screen, reusing its pixels while a press is in progress.

        A press changes the frame on every iteration (the ring grows), so the whole frame cannot be
        reused, but the screen underneath does not change. Its pixels are kept from the first frame of
        the press and pasted back, so only the ring is drawn again. The paste replaces every channel,
        which makes the result identical to drawing the screen onto the same blank canvas.
        """
        screen_key = self.current_screen.cache_key() if self.current_press_duration > 0 else None
        if screen_key is None:
            self._base = None
            self.current_screen.draw(draw, image)
            return

        key = (self.current_index, screen_key, image.size)
        if self._base is not None and self._base[0] == key:
            image.paste(self._base[1], (0, 0))
            return
        self.current_screen.draw(draw, image)
        self._base = (key, image.copy())

    def cache_key(self) -> Hashable | None:
        """
        What the next frame depends on, or None when it must be drawn every time (never reused).

        The key ``("off", None)`` stands for the blank screen while the device is off: it never
        changes, so the black frame is composed once.

        A press in progress may be showing the progress ring, and an animated screen has no key,
        so neither is ever reused.
        """
        if not self.device_on:
            return ("off", None)
        screen_key = None if self.current_press_duration > 0 else self.current_screen.cache_key()
        if screen_key is None:
            return None
        return (self.current_index, screen_key)

    def toggle_device_state(self) -> None:
        """Toggle the device state between on and off."""
        self.device_on = not self.device_on
        self.current_press_duration = 0.0
        self.input_handler.reset_press_state()

        if self.device_on:
            self.current_index = self._app.STARTING_SCREEN_INDEX
            logger.info("Display turned ON")
        else:
            logger.info("Display turned OFF")

    def handle_button_press(self) -> None:
        """Handle a short press: wake the display, or move to the next screen."""
        if not self.device_on:
            self.device_on = True
            self.current_index = self._app.STARTING_SCREEN_INDEX
            self.current_press_duration = 0.0
            logger.info("Display turned ON (button press)")
            return

        old_index = self.current_index
        self.current_index = (self.current_index + 1) % len(self.screens)
        logger.info("Screen switched: %s -> %s", old_index + 1, self.current_index + 1)
