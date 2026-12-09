"""
Main application entry point.
"""

import argparse
import logging
import os
import platform
import signal
import threading
import time
from collections.abc import Mapping, Sequence

from bootstrap import Providers, build_providers, build_screens
from config.config import DISPLAY_MODES, Config, is_raspberry_pi, load_config
from devices.device import ClosableDevice, Device, ScreenTrackingDevice
from input_handler import InputHandler
from logger import AppLogger, get_logger
from rendering import compose_frame
from screen_manager import ScreenManager
from views.screen import ScreenContext

logger = get_logger("Main")

# Set by the signal handlers and by the window when it is closed
shutdown = threading.Event()


def signal_handler(sig, frame) -> None:
    """Handle interrupt signals."""
    logger.info("Interrupt signal received")
    shutdown.set()


def request_shutdown() -> None:
    """Request graceful shutdown (called by FakeDisplay)."""
    logger.info("Shutdown requested by display")
    shutdown.set()


def resolve_display_type(requested: str) -> str:
    """Turn ``auto`` into the display that fits this machine."""
    if requested == "auto":
        return "raspberry" if is_raspberry_pi() else "window"
    return requested


def setup_device(
    config: Config,
    display_type: str,
    input_handler: InputHandler,
    screen_manager: ScreenManager,
    esp32_host: str | None = None,
) -> Device:
    """Set up the display device for ``display_type``."""
    hardware = config.hardware
    logger.info(f"Setting up {display_type} display")

    if display_type == "raspberry":
        from devices.ILI9163 import ILI9163

        logger.info(f"Initializing ILI9163 display ({hardware.SCREEN_WIDTH}x{hardware.SCREEN_HEIGHT})")
        return ILI9163(
            spi_bus=hardware.SPI_BUS,
            spi_device=hardware.SPI_DEVICE,
            dc_pin=hardware.DC_PIN,
            rst_pin=hardware.RST_PIN,
            cs_pin=hardware.CS_PIN,
            width=hardware.SCREEN_WIDTH,
            height=hardware.SCREEN_HEIGHT,
            rotation=hardware.SCREEN_ROTATE,
        )

    if display_type == "window":
        import tkinter as tk

        from devices.fake_display import FakeDisplay

        logger.info("Initializing Tkinter simulation window")
        root = tk.Tk()
        input_handler.register_keybinding(root)
        return FakeDisplay(
            hardware.SCREEN_WIDTH,
            hardware.SCREEN_HEIGHT,
            root,
            on_close=request_shutdown,
            display_config=config.display,
        )

    if display_type == "esp32":
        from devices.esp32_wifi_display import ESP32WiFiDisplay

        if not esp32_host:
            raise ValueError(
                "ESP32 host address required for ESP32 display mode (--esp32-host or ESP32_HOST)"
            )

        logger.info(f"Initializing ESP32 WiFi display at {esp32_host}")
        device = ESP32WiFiDisplay(
            esp32_host,
            port=config.display.ESP32_PORT,
            width=hardware.SCREEN_WIDTH,
            height=hardware.SCREEN_HEIGHT,
            reconnect_indefinitely=config.display.ESP32_RECONNECT_INDEFINITELY,
            chunk_size=config.display.ESP32_CHUNK_SIZE,
        )

        def on_request_next(last_screen: str) -> None:
            logger.debug(f"ESP32 requested next screen (was: {last_screen})")
            screen_manager.request_next_screen()

        def on_request_stop() -> None:
            logger.debug("ESP32 requested stop sending")

        device.on_request_next_screen = on_request_next
        device.on_request_stop_sending = on_request_stop
        return device

    raise ValueError(f"Unsupported display type: {display_type}")


def main_loop(device: Device, screen_manager: ScreenManager, config: Config, display_type: str) -> None:
    """Run frames until shutdown is requested or the window closes."""
    size = (config.hardware.SCREEN_WIDTH, config.hardware.SCREEN_HEIGHT)
    frame_duration = 1 / config.app.FPS

    last_frame_time = time.monotonic()
    frame_count = 0
    fps_timer = last_frame_time

    logger.info(f"Starting main loop (target FPS: {config.app.FPS})")

    try:
        while not shutdown.is_set():
            if isinstance(device, ClosableDevice) and device.is_closed():
                logger.info("Display window closed")
                break

            elapsed = time.monotonic() - last_frame_time
            if elapsed < frame_duration:
                time.sleep(frame_duration - elapsed)

            current_time = time.monotonic()
            delta_time = current_time - last_frame_time
            last_frame_time = current_time

            screen_manager.update(delta_time)
            frame = compose_frame(screen_manager, size)

            if isinstance(device, ScreenTrackingDevice):
                device.set_screen_id(f"screen{screen_manager.current_index + 1}")

            device.display(frame)
            if display_type == "window":
                device.update()

            frame_count += 1
            if current_time - fps_timer >= 5.0:
                logger.debug(f"Actual FPS: {frame_count / (current_time - fps_timer):.1f}")
                frame_count = 0
                fps_timer = current_time

    except Exception as error:
        logger.error(f"Error in main loop: {error}", exc_info=True)
        raise


def parse_args(argv: Sequence[str] | None, config: Config) -> argparse.Namespace:
    """Parse the command line. Options default to the environment-derived configuration."""
    parser = argparse.ArgumentParser(description="LCD Stats Display")
    parser.add_argument(
        "--display",
        default=config.runtime.DISPLAY_MODE,
        choices=DISPLAY_MODES,
        help="Display type to use (default: DISPLAY_MODE or auto)",
    )
    parser.add_argument(
        "--esp32-host",
        default=config.runtime.ESP32_HOST or None,
        help="ESP32 host IP address for WiFi display (default: ESP32_HOST)",
    )
    parser.add_argument("--debug", action="store_true", help="Enable debug logging")
    parser.add_argument("--log-file", help="Also write logs to this rotating file")
    args = parser.parse_args(argv)
    if not args.esp32_host:
        args.esp32_host = None
    return args


def main(argv: Sequence[str] | None = None, env: Mapping[str, str] | None = None) -> None:
    """Main entry point for the application."""
    config = load_config(os.environ if env is None else env)
    args = parse_args(argv, config)

    AppLogger.setup(level=logging.DEBUG if args.debug else logging.INFO, log_file=args.log_file)

    signal.signal(signal.SIGINT, signal_handler)
    signal.signal(signal.SIGTERM, signal_handler)

    display_type = resolve_display_type(args.display)
    use_gpio = display_type == "raspberry"

    logger.info("=" * 50)
    logger.info("LCD Stats Display Starting")
    logger.info("=" * 50)
    logger.info(f"Display mode: {display_type}")
    logger.info(f"Data: {'simulated (demo)' if config.runtime.DEMO else 'real'}")
    logger.info(f"Python version: {platform.python_version()}")
    if args.esp32_host:
        logger.info(f"ESP32 host: {args.esp32_host}")
    for note in config.warnings():
        logger.warning(note)

    providers: Providers | None = None
    input_handler: InputHandler | None = None
    device: Device | None = None
    try:
        logger.info("Initializing input handler")
        input_handler = InputHandler(config.app, config.hardware, use_gpio=use_gpio)

        logger.info("Initializing providers and screens")
        providers = build_providers(config)
        screens = build_screens(ScreenContext.create(config), providers)
        providers.start()

        screen_manager = ScreenManager(screens, input_handler, config.app, config.visual)
        device = setup_device(config, display_type, input_handler, screen_manager, args.esp32_host)

        logger.info("Device setup complete")
        main_loop(device, screen_manager, config, display_type)

    except KeyboardInterrupt:
        logger.info("Keyboard interrupt received, shutting down...")
    except Exception as error:
        logger.critical(f"Fatal error: {error}", exc_info=True)
    finally:
        _shutdown(device, input_handler, providers)


def _shutdown(device: Device | None, input_handler: InputHandler | None, providers: Providers | None) -> None:
    """Release everything. Each step runs even if an earlier one fails."""
    if providers:
        providers.stop()
    if device:
        logger.info("Cleaning up device")
        try:
            device.clear()
        except Exception:
            logger.exception("Could not clear the display")
        try:
            device.close()
        except Exception:
            logger.exception("Could not close the display")
    if input_handler:
        input_handler.close()

    logger.info("LCD Stats Display Stopped")


if __name__ == "__main__":
    main()
