"""
ILI9163 LCD display driver for Raspberry Pi.
"""

import contextlib
import numbers
import time

import numpy as np
import spidev
from periphery import GPIO
from PIL import Image

from devices.device import Device
from logger import get_logger
from utils.rgb565 import pack_rgb565, rgb565_to_bytes

logger = get_logger("ILI9163")

# GPIO chip path used when the caller does not pass one
DEFAULT_GPIO_CHIP = "/dev/gpiochip0"

# Default display dimensions
DEFAULT_WIDTH = 128
DEFAULT_HEIGHT = 128

# Common color definitions (RGB565)
COLOR_BLACK = 0x0000

# SPI configuration
SPI_SPEED_HZ = 30_000_000
SPI_MODE = 0b11

# A failing SPI bus is reported at most this often, in seconds
ERROR_LOG_INTERVAL = 30.0

# Pause before the next full-frame write after a failure: 0.5 s, doubling, capped at 10 s
RETRY_BACKOFF_BASE = 0.5
MAX_RETRY_BACKOFF = 10.0

# Display command constants
CMD_SWRESET = 0x01
CMD_SLPOUT = 0x11
CMD_PIXFMT = 0x3A
CMD_MADCTL = 0x36
CMD_FRMCTR1 = 0xB1
CMD_INVCTR = 0xB4
CMD_PWCTR1 = 0xC0
CMD_PWCTR2 = 0xC1
CMD_VMCTR1 = 0xC5
CMD_VMOFCTR = 0xC7
CMD_GCV = 0xE2
CMD_CASET = 0x2A
CMD_PASET = 0x2B
CMD_RAMWR = 0x2C
CMD_INVOFF = 0x20
CMD_DISPON = 0x29

# Largest window offset accepted, the same bound the PANEL_*_OFFSET settings use
MAX_OFFSET = 64

# MADCTL values for each rotation (including BGR bit):
# 0 is BGR, 90 is MX | MV | BGR, 180 is MY | MX | BGR and 270 is MY | MV | BGR
ROTATION_MADCTL = {
    0: 0x08,
    90: 0xA8,
    180: 0xC8,
    270: 0x68,
}


def _validate_offset(name: str, value: object) -> int:
    """Return ``value`` as an int if it is a whole number from 0 to MAX_OFFSET, else raise ValueError."""
    if isinstance(value, bool) or not isinstance(value, (numbers.Integral, float)):
        raise ValueError(f"{name} must be a number, got {value!r}")
    if isinstance(value, float) and not value.is_integer():
        raise ValueError(f"{name} must be a whole number, got {value!r}")
    if not 0 <= value <= MAX_OFFSET:
        raise ValueError(f"{name} must be between 0 and {MAX_OFFSET}, got {value!r}")
    return int(value)


def _now() -> float:
    """Monotonic seconds. A function of its own so tests can move time."""
    return time.monotonic()


class ILI9163(Device):
    """SPI driver for a 128x128 ILI9163 panel with software-controlled DC, RST and CS lines."""

    def __init__(
        self,
        spi_bus: int = 0,
        spi_device: int = 0,
        dc_pin: int = 25,
        rst_pin: int = 24,
        cs_pin: int = 5,
        width: int = DEFAULT_WIDTH,
        height: int = DEFAULT_HEIGHT,
        rotation: int = 180,
        gpio_chip: str = DEFAULT_GPIO_CHIP,
        column_offset: int = 0,
        row_offset: int = 0,
    ) -> None:
        """
        Initialize the display and SPI connection.

        Args:
            spi_bus (int): SPI bus number.
            spi_device (int): SPI device number.
            dc_pin (int): GPIO pin for Data/Command control.
            rst_pin (int): GPIO pin for hardware reset.
            cs_pin (int): GPIO pin for Chip Select.
            width (int): Display width in pixels.
            height (int): Display height in pixels.
            rotation (int): Display rotation in degrees (0, 90, 180, 270).
            gpio_chip (str): GPIO character device that carries the header pins.
            column_offset (int): Pixels added to every column address. Some 128x128 modules sit on a
                larger controller RAM and need 2 here. The default 0 is the original behaviour.
            row_offset (int): Pixels added to every row address. Some modules need 3. Default 0.
        """
        super().__init__(width, height)

        self.column_offset = _validate_offset("column_offset", column_offset)
        self.row_offset = _validate_offset("row_offset", row_offset)

        self.rotation = int(rotation) % 360
        if self.rotation not in ROTATION_MADCTL:
            raise ValueError(f"Unsupported rotation: {self.rotation}")

        self.dc = self.rst = self.cs = self.spi = None
        self._closed = False

        logger.info("Initializing ILI9163 display: %sx%s, rotation=%s", width, height, self.rotation)
        logger.debug("GPIO pins - DC:%s, RST:%s, CS:%s", dc_pin, rst_pin, cs_pin)
        logger.debug("SPI config - Bus:%s, Device:%s, Speed:%sHz", spi_bus, spi_device, SPI_SPEED_HZ)

        self.front_buffer: np.ndarray = np.zeros((height, width), dtype=np.uint16)
        self.back_buffer: np.ndarray = np.zeros_like(self.front_buffer)
        self._display_ready = False
        self._frame_on_panel = False

        # Failure throttling, see _record_failure
        self._failures = 0
        self._suppressed = 0
        self._last_error_log = float("-inf")
        self._retry_at = 0.0

        try:
            self.dc = GPIO(gpio_chip, dc_pin, "out")
            self.rst = GPIO(gpio_chip, rst_pin, "out")
            self.cs = GPIO(gpio_chip, cs_pin, "out")
            logger.debug("GPIO pins initialized successfully")

            self._setup_spi(spi_bus, spi_device)

            logger.info("Initializing display hardware...")
            self._init_display()
            time.sleep(0.5)
            self._display_ready = True
        except Exception:
            # The caller logs the traceback, so only release the hardware here.
            self.close()
            raise

        logger.info("Display initialization complete")
        self.clear()

    def _setup_spi(self, bus: int, device: int) -> None:
        """Initialize and configure the SPI interface."""
        self.spi = spidev.SpiDev()
        self.spi.open(bus, device)
        self.spi.max_speed_hz = SPI_SPEED_HZ
        self.spi.mode = SPI_MODE
        self.spi.bits_per_word = 8
        self.spi.lsbfirst = False
        logger.debug("SPI initialized: bus=%s, device=%s", bus, device)

    def _hardware_reset(self) -> None:
        """Perform a hardware reset sequence using the RST GPIO pin."""
        logger.debug("Performing hardware reset")
        self.rst.write(False)
        time.sleep(0.25)
        self.rst.write(True)
        time.sleep(0.3)

    def _write(self, data: bytes | list[int], is_command: bool = True) -> None:
        """
        Send a command or data to the display over SPI.

        ``writebytes2`` splits buffers larger than the kernel SPI buffer by itself, so a
        full frame is a single call. ``xfer2`` is limited to that buffer and cannot carry one.

        Args:
            data (bytes | list[int]): Bytes to send.
            is_command (bool): True to send a command, False to send data.
        """
        self.cs.write(False)
        self.dc.write(not is_command)
        try:
            self.spi.writebytes2(data)
        finally:
            self.cs.write(True)

    def _init_display(self) -> None:
        """Send the initialization sequence to prepare the display."""
        self._hardware_reset()
        madctl = ROTATION_MADCTL[self.rotation]

        init_sequence = [
            (CMD_SWRESET, None, 200),
            (CMD_SLPOUT, None, 150),
            # 16 bits per pixel
            (CMD_PIXFMT, [0x05], 10),
            # Rotation + BGR
            (CMD_MADCTL, [madctl], 10),
            (CMD_FRMCTR1, [0x01, 0x2C], 10),
            (CMD_INVCTR, [0x07], 10),
            (CMD_PWCTR1, [0x0A, 0x02], 10),
            (CMD_PWCTR2, [0x02], 10),
            (CMD_VMCTR1, [0x50, 0x5B], 10),
            (CMD_VMOFCTR, [0x27], 10),
            (CMD_GCV, [0x1D, 0x0A, 0x09], 10),
            (CMD_CASET, [0x00, 0x00, 0x00, 0x7F], 10),
            (CMD_PASET, [0x00, 0x00, 0x00, 0x7F], 10),
            (CMD_INVOFF, None, 10),
            (CMD_DISPON, None, 150),
        ]

        logger.debug("Sending initialization sequence")
        for cmd, args, delay in init_sequence:
            self._write([cmd], is_command=True)
            if args:
                self._write(args, is_command=False)
            time.sleep(delay / 1000)

    @staticmethod
    def _pack_coords(start: int, end: int) -> list[int]:
        """Convert start and end coordinates into a 4-byte list for commands."""
        return [start >> 8, start & 0xFF, end >> 8, end & 0xFF]

    def set_window(self, x0: int = 0, y0: int = 0, x1: int | None = None, y1: int | None = None) -> None:
        """Select the rectangle that the next pixel data fills, shifted by the panel offsets."""
        x1 = x1 if x1 is not None else self.width - 1
        y1 = y1 if y1 is not None else self.height - 1
        cx, cy = self.column_offset, self.row_offset
        # Each command byte goes with DC low and its parameters with DC high. Sent as
        # commands, the parameters would be read as NOP or undefined opcodes and the
        # window would silently stay at whatever the init sequence set.
        self._write([CMD_CASET], is_command=True)
        self._write(self._pack_coords(x0 + cx, x1 + cx), is_command=False)
        self._write([CMD_PASET], is_command=True)
        self._write(self._pack_coords(y0 + cy, y1 + cy), is_command=False)
        self._write([CMD_RAMWR], is_command=True)

    def clear(self, color: int = COLOR_BLACK) -> None:
        """
        Fill the screen with a single color.

        Args:
            color (int): 16-bit RGB565 color value. Defaults to black.
        """
        self.back_buffer.fill(color)
        self.update()
        logger.debug("Display cleared (color: 0x%04X)", color)

    def update(self) -> None:
        """Swap the buffers and send the front buffer to the display."""
        if not self._display_ready:
            return
        self.swap_buffers()
        self._frame_on_panel = False
        self.set_window()
        self._write(rgb565_to_bytes(self.front_buffer, big_endian=True), is_command=False)
        self._frame_on_panel = True

    def display(self, image: Image.Image) -> None:
        """
        Convert a PIL Image to RGB565 and show it on the screen.

        A frame identical to the one already on the panel is not sent again.

        Args:
            image (PIL.Image.Image): Input image to display.
        """
        now = _now()
        if now < self._retry_at:
            return
        try:
            packed = pack_rgb565(image, (self.width, self.height))
            if self._frame_on_panel and np.array_equal(packed, self.front_buffer):
                return
            np.copyto(self.back_buffer, packed)
            self.update()
        except Exception as error:
            self._record_failure(now, error)
        else:
            if self._failures:
                logger.info("Display recovered after %s failed frames", self._failures)
                self._failures = 0
                self._retry_at = 0.0

    def _record_failure(self, now: float, error: Exception) -> None:
        """
        Log a failed frame without flooding the log, and back off before the next full-frame write.

        The first failure is logged at once, then at most one line per ``ERROR_LOG_INTERVAL`` with
        the number of frames lost since. Each consecutive failure doubles the pause, up to
        ``MAX_RETRY_BACKOFF``, instead of repeating a full-frame write at the render rate.
        """
        self._failures += 1
        self._suppressed += 1
        if now - self._last_error_log >= ERROR_LOG_INTERVAL:
            logger.error(
                "Failed to display image: %s (%s failed frames since the last report)",
                error,
                self._suppressed,
            )
            self._last_error_log = now
            self._suppressed = 0
        backoff = min(MAX_RETRY_BACKOFF, RETRY_BACKOFF_BASE * 2 ** (self._failures - 1))
        self._retry_at = now + backoff

    def swap_buffers(self) -> None:
        """Copy the back buffer into the front buffer."""
        np.copyto(self.front_buffer, self.back_buffer)

    def close(self) -> None:
        """Release SPI and GPIO. Safe to call more than once."""
        if self._closed:
            return
        self._closed = True
        self._display_ready = False
        logger.debug("Cleaning up ILI9163 resources")
        for name in ("spi", "dc", "rst", "cs"):
            resource = getattr(self, name, None)
            if resource is None:
                continue
            try:
                resource.close()
            except Exception as error:
                logger.debug("Error closing %s: %s", name, error)
            setattr(self, name, None)

    def __del__(self) -> None:
        """Release the hardware if the owner forgot to call close()."""
        with contextlib.suppress(Exception):
            self.close()
