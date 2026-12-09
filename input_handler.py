"""
Input handler for button presses.

One state machine serves both the GPIO button and the keyboard: each frame it reads
whether the button is down and derives short and long presses from that. A long press
fires while the button is still held, a short press fires on release.
"""

import time
from collections.abc import Callable

from config.config import AppConfig, HardwareConfig
from logger import get_logger

logger = get_logger("InputHandler")

GPIO_CHIP_PATH = "/dev/gpiochip0"


class InputHandler:
    """Handles button input for both GPIO and keyboard."""

    def __init__(
        self,
        app: AppConfig | None = None,
        hardware: HardwareConfig | None = None,
        *,
        use_gpio: bool = False,
        clock: Callable[[], float] = time.monotonic,
        button_reader: Callable[[], bool] | None = None,
    ) -> None:
        """
        Initialize the InputHandler.

        Args:
            app: Timing configuration.
            hardware: Pin configuration.
            use_gpio: Read the physical button (False for the window and ESP32 modes).
            clock: Monotonic clock in seconds.
            button_reader: Replaces the GPIO read, returns True while the button is down.
        """
        self._app = app or AppConfig()
        self._hardware = hardware or HardwareConfig()
        self._clock = clock
        self._reader = button_reader
        self._gpio = None

        self._key_down = False
        self._pressed_since: float | None = None
        self._long_handled = False
        self._suppress_until_release = False
        self._short_press_detected = False
        self._long_press_detected = False
        self._window = None

        if use_gpio and button_reader is None:
            self._init_gpio()
        elif not use_gpio and button_reader is None:
            logger.info("GPIO disabled (window or ESP32 mode)")

    def _init_gpio(self) -> None:
        """Initialize GPIO for button input. The button is active low with a pull-up."""
        try:
            from periphery import GPIO

            self._gpio = GPIO(GPIO_CHIP_PATH, self._hardware.BUTTON_PIN, "in", bias="pull_up")
            self._reader = lambda: not self._gpio.read()
            logger.info(f"GPIO initialized (pin {self._hardware.BUTTON_PIN})")
        except ImportError:
            logger.error("periphery module not found, button input disabled")
        except Exception as error:
            logger.error(f"GPIO initialization failed: {error}")
            logger.warning("Continuing without GPIO, button input disabled")

    def register_keybinding(self, window) -> None:
        """Register the space bar as the button on a Tkinter window."""
        self._window = window
        window.bind("<KeyPress-space>", self._on_key_press)
        window.bind("<KeyRelease-space>", self._on_key_release)
        logger.info("Keyboard bindings registered (Spacebar = button)")

    def _on_key_press(self, event) -> None:
        self._key_down = True

    def _on_key_release(self, event) -> None:
        self._key_down = False

    def _is_down(self) -> bool:
        """Whether the button, from any source, is down right now."""
        if self._key_down:
            return True
        if self._reader is None:
            return False
        try:
            return bool(self._reader())
        except Exception as error:
            logger.error(f"Button read failed, input disabled: {error}")
            self._reader = None
            return False

    def update(self) -> None:
        """Advance the press state machine. Call once per frame."""
        now = self._clock()

        if not self._is_down():
            self._suppress_until_release = False
            if self._pressed_since is not None:
                self._finish_press(now - self._pressed_since)
                self._pressed_since = None
            return

        if self._suppress_until_release:
            return

        if self._pressed_since is None:
            self._pressed_since = now
            self._long_handled = False
            logger.debug("Button press detected")
        elif not self._long_handled and now - self._pressed_since >= self._app.LONG_PRESS_THRESHOLD:
            self._long_press_detected = True
            self._long_handled = True
            logger.info(f"Long press detected ({now - self._pressed_since:.1f}s)")

    def _finish_press(self, duration: float) -> None:
        """Classify a press that was just released."""
        if self._long_handled:
            return
        if duration < self._app.DEBOUNCE_SECONDS:
            logger.debug(f"Ignored bounce ({duration * 1000:.0f}ms)")
        elif duration >= self._app.LONG_PRESS_THRESHOLD:
            self._long_press_detected = True
            logger.info(f"Long press detected ({duration:.1f}s)")
        else:
            self._short_press_detected = True
            logger.debug(f"Short press detected ({duration:.2f}s)")

    def was_button_pressed(self) -> bool:
        """True once after a short press."""
        was_pressed = self._short_press_detected
        self._short_press_detected = False
        return was_pressed

    def was_long_press(self) -> bool:
        """True once after a long press."""
        was_long = self._long_press_detected
        self._long_press_detected = False
        return was_long

    def get_current_press_duration(self) -> float:
        """Duration of the press in progress, 0 when the button is up."""
        if self._pressed_since is None or self._suppress_until_release:
            return 0.0
        return self._clock() - self._pressed_since

    def is_button_pressed(self) -> bool:
        """True while the button is down."""
        return self._pressed_since is not None

    def reset_press_state(self) -> None:
        """Forget the current press. A button still held is ignored until it is released."""
        self._suppress_until_release = self._is_down()
        self._pressed_since = None
        self._short_press_detected = False
        self._long_press_detected = False
        self._long_handled = False
        logger.debug("Button press state reset")

    def close(self) -> None:
        """Release the GPIO line."""
        if self._gpio is not None:
            try:
                self._gpio.close()
            except Exception as error:
                logger.debug(f"Error closing GPIO: {error}")
            self._gpio = None
        self._reader = None
