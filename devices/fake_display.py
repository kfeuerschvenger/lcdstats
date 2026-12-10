"""
Fake display device for development/testing on non-Raspberry Pi systems.
"""

import tkinter as tk
from collections.abc import Callable

from PIL import Image, ImageTk

from config.config import DisplayConfig
from devices.device import Device
from logger import get_logger

logger = get_logger("FakeDisplay")


class FakeDisplay(Device):
    """Simulated display using Tkinter for development."""

    def __init__(
        self,
        width: int,
        height: int,
        root: tk.Tk,
        on_close: Callable[[], None] | None = None,
        display_config: DisplayConfig | None = None,
    ) -> None:
        """Create the canvas inside ``root``. ``on_close`` runs when the window is closed."""
        super().__init__(width, height)
        self.root = root
        self.closed = False
        self.on_close = on_close
        self._config = display_config or DisplayConfig()
        scale = self._config.SCALE_FACTOR
        self._scaled_size = (width * scale, height * scale)

        self.root.title("Fake LCD Display")
        self.root.protocol("WM_DELETE_WINDOW", self._handle_window_close)

        self.canvas = tk.Canvas(
            self.root,
            width=self._scaled_size[0],
            height=self._scaled_size[1],
            bg=self._config.BACKGROUND_COLOR,
            highlightthickness=0,
        )
        self.canvas.pack()

        # The photo image and the canvas item are created once and updated in place
        self.tk_image: ImageTk.PhotoImage | None = None
        self._canvas_item: int | None = None
        self._last_frame: bytes | None = None

        logger.info("FakeDisplay initialized: %sx%s (scale %sx)", width, height, scale)

    def _handle_window_close(self) -> None:
        """Handle window close event (X button)."""
        logger.info("Window close requested by user")
        self.closed = True

        if self.on_close:
            self.on_close()

        try:
            self.root.quit()
            self.root.destroy()
        except Exception as error:
            logger.exception("Error closing window: %s", error)

    def display(self, image: Image.Image) -> None:
        """Display the given PIL image on the canvas. A frame identical to the last is skipped."""
        if self.closed or not self._window_exists():
            return

        try:
            self._draw(image)
        except tk.TclError:
            self.closed = True

    def _window_exists(self) -> bool:
        """Whether the Tk window is still alive. A window that is gone marks the display closed."""
        try:
            exists = bool(self.root.winfo_exists())
        except tk.TclError:
            self.closed = True
            return False
        if not exists:
            self.closed = True
            logger.warning("Tkinter window no longer exists")
        return exists

    def _draw(self, image: Image.Image) -> None:
        """Paint the image on the canvas unless it equals the previous frame."""
        if image.mode == "RGBA":
            background = Image.new("RGBA", image.size, (0, 0, 0, 255))
            image = Image.alpha_composite(background, image)
        rgb_image = image.convert("RGB")

        frame = rgb_image.tobytes()
        if frame == self._last_frame:
            return
        self._last_frame = frame

        scaled = rgb_image.resize(self._scaled_size, Image.Resampling.NEAREST)
        if self.tk_image is None:
            self.tk_image = ImageTk.PhotoImage(scaled)
            self._canvas_item = self.canvas.create_image(
                self._scaled_size[0] // 2,
                self._scaled_size[1] // 2,
                anchor=tk.CENTER,
                image=self.tk_image,
            )
        else:
            self.tk_image.paste(scaled)

    def clear(self) -> None:
        """Clear the display by filling it with black."""
        if not self.closed:
            self.display(Image.new("RGB", (self.width, self.height), self._config.CLEAR_COLOR))
            logger.debug("Display cleared")

    def update(self) -> None:
        """Process pending Tkinter events. This is the only place the event loop is pumped."""
        if self.closed:
            return
        try:
            self.root.update()
        except tk.TclError:
            self.closed = True

    def close(self) -> None:
        """Close the Tkinter window."""
        if not self.closed:
            logger.info("FakeDisplay closing")
            self.closed = True
            try:
                self.root.quit()
                self.root.destroy()
            except Exception as error:
                logger.debug("Window already closed: %s", error)

    def is_closed(self) -> bool:
        """Check if the display has been closed."""
        return self.closed
