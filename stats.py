"""
Main application entry point.
"""
import platform
import time
import logging
import signal
from typing import Optional
from PIL import Image, ImageDraw

from devices.device import Device, ClosableDevice, ScreenTrackingDevice
from screen_manager import ScreenManager
from input_handler import InputHandler
from config.config import hardware, app
from logger import AppLogger, get_logger

from views.main_screen import MainScreen
from views.secondary_screen import SecondaryScreen
from views.third_screen import ThirdScreen
from views.fourth_screen import FourthScreen

logger = get_logger('Main')


# --- Environment Check ---
def is_raspberry_pi() -> bool:
    """Check if the current platform is a Raspberry Pi."""
    if platform.system() != "Linux":
        return False
    machine = platform.uname().machine
    return machine.startswith(('arm', 'aarch', 'rpi'))


IS_RASPBERRY = is_raspberry_pi()
FRAME_DURATION = 1 / app.FPS

# Global flag to signal shutdown
shutdown_requested = False


def signal_handler(sig, frame):
    """Handle interrupt signals."""
    global shutdown_requested
    logger.info("Interrupt signal received")
    shutdown_requested = True


def request_shutdown():
    """Request graceful shutdown (called by FakeDisplay)."""
    global shutdown_requested
    logger.info("Shutdown requested by display")
    shutdown_requested = True


# --- Device Setup ---
def setup_device(
    input_handler_instance: InputHandler,
    screen_manager_instance: ScreenManager,
    display_type: str = "auto",
    esp32_host: Optional[str] = None
) -> Device:
    """Set up the display device based on the environment."""
    if display_type == "auto":
        display_type = "raspberry" if IS_RASPBERRY else "window"
    
    logger.info(f"Setting up {display_type} display")

    if display_type == "raspberry":
        from devices.ILI9163 import ILI9163
        logger.info(f"Initializing ILI9163 display ({hardware.SCREEN_WIDTH}x{hardware.SCREEN_HEIGHT})")
        return ILI9163(
            width=hardware.SCREEN_WIDTH,
            height=hardware.SCREEN_HEIGHT,
            rotation=hardware.SCREEN_ROTATE
        )

    elif display_type == "window":
        import tkinter as tk
        from devices.fake_display import FakeDisplay
        logger.info("Initializing Tkinter simulation window")
        root = tk.Tk()
        input_handler_instance.register_keybinding(root)
        
        return FakeDisplay(
            hardware.SCREEN_WIDTH, 
            hardware.SCREEN_HEIGHT, 
            root,
            on_close=request_shutdown
        )

    elif display_type == "esp32":
        from devices.esp32_wifi_display import ESP32WiFiDisplay
        from config.config import display as display_config

        if not esp32_host:
            raise ValueError("ESP32 host address required for ESP32 display mode")

        logger.info(f"Initializing ESP32 WiFi display at {esp32_host}")
        
        device = ESP32WiFiDisplay(
            esp32_host,
            port=display_config.ESP32_PORT,
            width=hardware.SCREEN_WIDTH,
            height=hardware.SCREEN_HEIGHT
        )

        # Setup callbacks
        def on_request_next(last_screen: str):
            logger.debug(f"ESP32 requested next screen (was: {last_screen})")
            screen_manager_instance.handle_button_press()

        def on_request_stop():
            logger.debug("ESP32 requested stop sending")

        device.on_request_next_screen = on_request_next
        device.on_request_stop_sending = on_request_stop

        return device

    else:
        raise ValueError(f"Unsupported display type: {display_type}")


# --- Main Loop ---
def main_loop(device: Device, screen_manager: ScreenManager, display_type: str) -> None:
    """Main loop for the application."""
    global shutdown_requested
    
    last_frame_time = time.monotonic()
    frame_count = 0
    fps_timer = time.monotonic()

    logger.info(f"Starting main loop (target FPS: {app.FPS})")

    try:
        while not shutdown_requested:
            if isinstance(device, ClosableDevice) and device.is_closed():
                logger.info("Display window closed")
                break

            # Limit frame rate
            now = time.monotonic()
            elapsed = now - last_frame_time
            if elapsed < FRAME_DURATION:
                time.sleep(FRAME_DURATION - elapsed)

            current_time = time.monotonic()
            delta_time = current_time - last_frame_time
            last_frame_time = current_time

            # Prepare frame
            frame = Image.new(
                'RGBA',
                (hardware.SCREEN_WIDTH, hardware.SCREEN_HEIGHT),
                (0, 0, 0, 0)
            )
            draw = ImageDraw.Draw(frame)

            # Update and draw current screen
            screen_manager.update(delta_time)
            screen_manager.draw(draw, frame)

            if isinstance(device, ScreenTrackingDevice):
                screen_id = f"screen{screen_manager.current_index + 1}"
                device.set_screen_id(screen_id)

            # Render to display
            if not IS_RASPBERRY:
                base = Image.new(
                    'RGBA',
                    (hardware.SCREEN_WIDTH, hardware.SCREEN_HEIGHT),
                    (0, 0, 0, 255)
                )
                final_image = Image.alpha_composite(base, frame)
                device.display(final_image)
            else:
                device.display(frame)

            if not IS_RASPBERRY or display_type == "window":
                device.update()

            # FPS counter (log every 5 seconds)
            frame_count += 1
            if current_time - fps_timer >= 5.0:
                actual_fps = frame_count / (current_time - fps_timer)
                logger.debug(f"Actual FPS: {actual_fps:.1f}")
                frame_count = 0
                fps_timer = current_time

    except Exception as e:
        logger.error(f"Error in main loop: {e}", exc_info=True)
        raise


# --- Entry Point ---
def main() -> None:
    """Main entry point for the application."""
    global shutdown_requested
    
    import argparse

    parser = argparse.ArgumentParser(description='LCD Stats Display')
    parser.add_argument(
        '--display',
        type=str,
        default='auto',
        choices=['auto', 'raspberry', 'window', 'esp32'],
        help='Display type to use'
    )
    parser.add_argument(
        '--esp32-host',
        type=str,
        help='ESP32 host IP address for WiFi display'
    )
    parser.add_argument(
        '--debug',
        action='store_true',
        help='Enable debug logging'
    )
    args = parser.parse_args()

    # Setup logging
    if args.debug:
        AppLogger.setup(level=logging.DEBUG)
        logger.info("Debug logging enabled")
    else:
        AppLogger.setup(level=logging.INFO)

    # Register signal handlers
    signal.signal(signal.SIGINT, signal_handler)
    signal.signal(signal.SIGTERM, signal_handler)

    # Log startup info
    logger.info("=" * 50)
    logger.info("LCD Stats Display Starting")
    logger.info("=" * 50)
    logger.info(f"Display mode: {args.display}")
    logger.info(f"Platform: {'Raspberry Pi' if IS_RASPBERRY else 'Desktop'}")
    logger.info(f"Python version: {platform.python_version()}")
    
    if args.esp32_host:
        logger.info(f"ESP32 host: {args.esp32_host}")

    # Determine if we need GPIO
    use_gpio = (args.display == 'raspberry' or (args.display == 'auto' and IS_RASPBERRY))

    device = None
    try:
        # Initialize input handler
        logger.info("Initializing input handler")
        input_handler_instance = InputHandler(IS_RASPBERRY, use_gpio=use_gpio)

        # Initialize screens
        logger.info("Initializing screens")
        screens = [
            MainScreen(IS_RASPBERRY, hardware.SCREEN_WIDTH, hardware.SCREEN_HEIGHT),
            SecondaryScreen(IS_RASPBERRY, hardware.SCREEN_WIDTH, hardware.SCREEN_HEIGHT),
            ThirdScreen(IS_RASPBERRY, hardware.SCREEN_WIDTH, hardware.SCREEN_HEIGHT),
            FourthScreen(IS_RASPBERRY, hardware.SCREEN_WIDTH, hardware.SCREEN_HEIGHT)
        ]

        # Initialize screen manager
        logger.info("Initializing screen manager")
        screen_manager = ScreenManager(screens, input_handler_instance)

        # Setup device
        device = setup_device(input_handler_instance, screen_manager, args.display, args.esp32_host)
        
        logger.info("Device setup complete")
        logger.info("=" * 50)
        
        # Run main loop
        main_loop(device, screen_manager, args.display)
        
    except KeyboardInterrupt:
        logger.info("")
        logger.info("Keyboard interrupt received, shutting down...")
    except Exception as e:
        logger.critical(f"Fatal error: {e}", exc_info=True)
        import traceback
        traceback.print_exc()
    finally:
        if device:
            logger.info("Cleaning up device")
            device.clear()
            device.close()
        
        logger.info("=" * 50)
        logger.info("LCD Stats Display Stopped")
        logger.info("=" * 50)


if __name__ == "__main__":
    main()