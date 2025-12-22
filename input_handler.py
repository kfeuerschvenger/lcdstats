"""
Input handler for button presses.
"""
import time
from config.config import app, hardware
from logger import get_logger

logger = get_logger('InputHandler')


class InputHandler:
    """Handles button input for both GPIO and keyboard."""
    
    def __init__(self, is_raspberry: bool = True, use_gpio: bool = True) -> None:
        """
        Initialize the InputHandler.

        Args:
            is_raspberry: Whether running on Raspberry Pi
            use_gpio: Whether to use GPIO (False for ESP32 WiFi mode)
        """
        self.is_raspberry = is_raspberry
        self.use_gpio = use_gpio
        
        # Button state tracking
        self._short_press_detected = False
        self._long_press_detected = False
        self._long_press_handled = False
        self._pressed_time = None
        self._is_pressed = False
        
        # Hardware references
        self._gpio_button = None
        self._window = None

        # Initialize GPIO if needed
        if self.is_raspberry and self.use_gpio:
            self._init_gpio()
        else:
            logger.info("GPIO disabled (simulation mode or ESP32 WiFi)")

    def _init_gpio(self) -> None:
        """Initialize GPIO for button input."""
        try:
            from periphery import GPIO
            self._gpio_button = GPIO(
                "/dev/gpiochip0", 
                hardware.BUTTON_PIN, 
                "in", 
                bias="pull_up"
            )
            logger.info(f"GPIO initialized successfully (pin {hardware.BUTTON_PIN})")
        except ImportError:
            logger.error("periphery module not found - GPIO disabled")
            self._gpio_button = None
            self.use_gpio = False
        except Exception as e:
            logger.error(f"GPIO initialization failed: {e}")
            logger.warning("Continuing without GPIO (button input disabled)")
            self._gpio_button = None
            self.use_gpio = False

    def register_keybinding(self, window) -> None:
        """Register keybinding for space key press and release events."""
        if not self.is_raspberry:
            self._window = window
            self._window.bind("<KeyPress-space>", self._on_key_press)
            self._window.bind("<KeyRelease-space>", self._on_key_release)
            logger.info("Keyboard bindings registered (Spacebar = button)")

    def _on_key_press(self, event) -> None:
        """Handle key press event."""
        if event.keysym == 'space' and not self._is_pressed:
            self._pressed_time = time.time()
            self._is_pressed = True
            self._long_press_handled = False
            logger.debug("Button press detected (keyboard)")

    def _on_key_release(self, event) -> None:
        """Handle key release event."""
        if event.keysym == 'space' and self._is_pressed:
            press_duration = time.time() - (self._pressed_time or 0)
            self._is_pressed = False
            self._pressed_time = None

            if press_duration >= app.LONG_PRESS_THRESHOLD:
                if not self._long_press_handled:
                    self._long_press_detected = True
                    logger.info(f"Long press detected ({press_duration:.1f}s)")
            else:
                self._short_press_detected = True
                logger.debug(f"Short press detected ({press_duration:.2f}s)")

            self._long_press_handled = False

    def update(self) -> None:
        """Update the button state and check for long/short press."""
        if not self._is_pressed:
            self._pressed_time = None
            self._long_press_handled = False

        # Handle Tkinter window events
        if not self.is_raspberry and self._window:
            self._window.update()

        # Handle GPIO button (only if GPIO is enabled)
        if self.is_raspberry and self.use_gpio and self._gpio_button:
            button_state = self._gpio_button.read()

            if not button_state:  # Button pressed (active low)
                if self._pressed_time is None:
                    self._pressed_time = time.time()
                    self._long_press_handled = False
                    logger.debug("Button press detected (GPIO)")
                elif not self._long_press_handled:
                    duration = time.time() - self._pressed_time
                    if duration >= app.LONG_PRESS_THRESHOLD:
                        self._long_press_detected = True
                        self._long_press_handled = True
                        logger.info(f"Long press detected ({duration:.1f}s)")
            elif self._pressed_time is not None:
                self._handle_press_release()
                self._pressed_time = None

    def _handle_press_release(self) -> None:
        """Handle the button press and release event."""
        press_duration = time.time() - (self._pressed_time or 0)
        if press_duration >= app.LONG_PRESS_THRESHOLD:
            if not self._long_press_handled:
                self._long_press_detected = True
                self._long_press_handled = True
                logger.info(f"Long press detected ({press_duration:.1f}s)")
        else:
            if not self._long_press_handled:
                self._short_press_detected = True
                logger.debug(f"Short press detected ({press_duration:.2f}s)")

    def was_button_pressed(self) -> bool:
        """Check if the button was pressed."""
        was_pressed = self._short_press_detected
        self._short_press_detected = False
        return was_pressed

    def was_long_press(self) -> bool:
        """Check if a long press was detected."""
        was_long = self._long_press_detected
        self._long_press_detected = False
        return was_long

    def get_current_press_duration(self) -> float:
        """Get the duration of the current press. 0 if not pressed."""
        if self._pressed_time is None:
            return 0.0
        return time.time() - self._pressed_time

    def is_button_pressed(self) -> bool:
        """Check if the button is currently pressed."""
        return self._is_pressed

    def reset_press_state(self) -> None:
        """Reset all button press states."""
        self._pressed_time = None
        self._short_press_detected = False
        self._long_press_detected = False
        self._long_press_handled = False
        self._is_pressed = False
        logger.debug("Button press state reset")