"""
Fake display device for development/testing on non-Raspberry Pi systems.
"""
import tkinter as tk
from PIL import ImageTk, Image

from devices.device import Device
from config.config import display as display_config
from logger import get_logger

logger = get_logger('FakeDisplay')


class FakeDisplay(Device):
    """Simulated display using Tkinter for development."""

    def __init__(self, width: int, height: int, root: tk.Tk, on_close=None):
        super().__init__(width, height)
        self.root = root
        self.closed = False
        self.on_close = on_close

        self.root.title("Fake LCD Display")

        self.root.protocol("WM_DELETE_WINDOW", self._handle_window_close)

        # Create a canvas with scaled size for better visibility
        self.canvas = tk.Canvas(
            self.root,
            width=width * display_config.SCALE_FACTOR,
            height=height * display_config.SCALE_FACTOR,
            bg=display_config.BACKGROUND_COLOR,
            highlightthickness=0
        )
        self.canvas.pack()
        self.tk_image = None
        self.alpha_bg = Image.new("RGBA", (width, height), (0, 0, 0, 0))

        logger.info(f"FakeDisplay initialized: {width}x{height} (scale {display_config.SCALE_FACTOR}x)")

    def _handle_window_close(self):
        """Handle window close event (X button)."""
        logger.info("Window close requested by user")
        self.closed = True

        # Call the on_close callback if it exists
        if self.on_close:
            self.on_close()

        # Destroy the window
        try:
            self.root.quit()  # Exit the mainloop
            self.root.destroy()  # Destroy the window
        except Exception as e:
            logger.error(f"Error closing window: {e}")

    def display(self, image: Image.Image):
        """Display the given PIL image on the canvas."""
        if self.closed:
            return

        try:
            if not self.root.winfo_exists():
                self.closed = True
                logger.warning("Tkinter window no longer exists")
                return
        except tk.TclError:
            # The window no longer exists, not an error
            self.closed = True
            return

        try:
            if image.mode != 'RGBA':
                image = image.convert('RGBA')

            composite = Image.alpha_composite(self.alpha_bg, image)
            rgb_image = composite.convert("RGB")

            scaled_image = rgb_image.resize(
                (self.width * display_config.SCALE_FACTOR,
                 self.height * display_config.SCALE_FACTOR),
                Image.NEAREST
            )

            self.tk_image = ImageTk.PhotoImage(scaled_image)
            self.canvas.create_image(
                (self.width * display_config.SCALE_FACTOR) // 2,
                (self.height * display_config.SCALE_FACTOR) // 2,
                anchor=tk.CENTER,
                image=self.tk_image
            )
        except tk.TclError:
            # The window was closed during the operation
            self.closed = True

    def clear(self):
        """Clear the display by filling it with black."""
        if not self.closed:
            try:
                clear_color = display_config.CLEAR_COLOR + (0,)
                self.display(Image.new('RGBA', (self.width, self.height), clear_color))
                logger.debug("Display cleared")
            except tk.TclError:
                self.closed = True

    def update(self) -> None:
        """Update the Tkinter event loop."""
        if self.closed:
            return
        try:
            self.root.update_idletasks()
            self.root.update()
        except tk.TclError:
            # Window closed, not an error
            self.closed = True

    def close(self):
        """Close the Tkinter window."""
        if not self.closed:
            logger.info("FakeDisplay closing")
            self.closed = True
            try:
                self.root.quit()
                self.root.destroy()
            except Exception as e:
                logger.debug(f"Window already closed: {e}")

    def is_closed(self) -> bool:
        """Check if the display has been closed."""
        return self.closed