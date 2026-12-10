"""
Main application entry point.
"""

import argparse
import logging
import os
import platform
import signal
import sys
import threading
import time
from collections.abc import Callable, Mapping, Sequence
from pathlib import Path
from types import FrameType

from bootstrap import Providers, build_providers, build_screens
from config.config import DISPLAY_MODES, Config, is_raspberry_pi, load_config
from devices.device import ClosableDevice, Device, ScreenTrackingDevice
from input_handler import InputHandler
from logger import AppLogger, get_logger
from rendering import FrameCache
from screen_manager import ScreenManager
from views.screen import ScreenContext

logger = get_logger("Main")

# Seconds between two sends of an unchanged frame
RESEND_INTERVAL = 1.0

# Seconds between two updates of the heartbeat file that the container health check reads
HEARTBEAT_INTERVAL = 1.0

# Names the file the main loop touches while it is alive. Unset, no heartbeat is written.
HEARTBEAT_ENV = "LCDSTATS_HEARTBEAT_FILE"

_heartbeat_warned = False

# The main loop sleeps on this event between frames. Setting it ends the sleep at once, so a
# next-screen request from the ESP32 receiver thread or a shutdown does not wait out the frame.
wake = threading.Event()


class ShutdownEvent(threading.Event):
    """The shutdown flag. Setting it also wakes the main loop."""

    def set(self) -> None:
        """Raise the flag and end the loop's sleep."""
        super().set()
        wake.set()


# Set by the window when it is closed
shutdown = ShutdownEvent()

# Set by the signal handlers. A signal runs on the main thread between two bytecodes, possibly
# while that thread holds the lock of an event, so the handler may take no lock: it assigns a
# plain flag, and the pacer notices it within MAX_WAIT_SLICE.
_signal_received = False

# Longest single wait of the pacer. It bounds how long a signal, which cannot wake an event,
# goes unnoticed.
MAX_WAIT_SLICE = 0.25


def signal_handler(sig: int, frame: FrameType | None) -> None:
    """Record an interrupt signal. Lock-free: see ``_signal_received``."""
    global _signal_received
    _signal_received = True


def stop_requested() -> bool:
    """True once a signal arrived or the shutdown event was set."""
    return _signal_received or shutdown.is_set()


def reset_stop_request() -> None:
    """Forget any earlier stop request."""
    global _signal_received
    _signal_received = False
    shutdown.clear()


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
    logger.info("Setting up %s display", display_type)

    if display_type == "raspberry":
        from devices.ILI9163 import ILI9163

        logger.info("Initializing ILI9163 display (%sx%s)", hardware.SCREEN_WIDTH, hardware.SCREEN_HEIGHT)
        return ILI9163(
            spi_bus=hardware.SPI_BUS,
            spi_device=hardware.SPI_DEVICE,
            dc_pin=hardware.DC_PIN,
            rst_pin=hardware.RST_PIN,
            cs_pin=hardware.CS_PIN,
            width=hardware.SCREEN_WIDTH,
            height=hardware.SCREEN_HEIGHT,
            rotation=hardware.SCREEN_ROTATE,
            gpio_chip=hardware.GPIO_CHIP,
            column_offset=hardware.COLUMN_OFFSET,
            row_offset=hardware.ROW_OFFSET,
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

        logger.info("Initializing ESP32 WiFi display at %s", esp32_host)
        device = ESP32WiFiDisplay(
            esp32_host,
            port=config.display.ESP32_PORT,
            width=hardware.SCREEN_WIDTH,
            height=hardware.SCREEN_HEIGHT,
            reconnect_indefinitely=config.display.ESP32_RECONNECT_INDEFINITELY,
            chunk_size=config.display.ESP32_CHUNK_SIZE,
        )

        def on_request_next(last_screen: str) -> None:
            """Advance to the next screen when the ESP32 asks for it."""
            logger.debug("ESP32 requested next screen (was: %s)", last_screen)
            screen_manager.request_next_screen()
            # A request raised while a frame is being composed leaves the event set, and the next
            # wait then returns at once: one extra immediate frame per press at most, harmless.
            wake.set()

        def on_request_stop() -> None:
            """Note that the ESP32 asked to stop receiving frames."""
            logger.debug("ESP32 requested stop sending")

        device.on_request_next_screen = on_request_next
        device.on_request_stop_sending = on_request_stop
        return device

    raise ValueError(f"Unsupported display type: {display_type}")


def touch_heartbeat(path: Path) -> None:
    """Update the heartbeat file's modification time. A failure is logged once, never raised."""
    global _heartbeat_warned
    try:
        path.touch()
    except OSError as error:
        if not _heartbeat_warned:
            _heartbeat_warned = True
            logger.warning("Cannot write the heartbeat file %s: %s", path, error)


def _beat_heartbeat(path: Path | None, now: float, last_beat: float) -> float:
    """Touch the heartbeat file when it is due and return the time of the latest beat."""
    if path is not None and now - last_beat >= HEARTBEAT_INTERVAL:
        touch_heartbeat(path)
        return now
    return last_beat


class FramePacer:
    """
    Schedules frames on absolute deadlines.

    Each frame is due one period after the previous deadline, so the lateness of a sleep never
    accumulates into a lower frame rate. A loop more than a period behind restarts its schedule
    from now instead of running frames back to back. The sleep is an event wait: setting the event
    (a next-screen request from the ESP32 receiver thread) ends it at once, and the frame that
    follows serves whatever raised it. The wait is cut into slices of at most ``MAX_WAIT_SLICE``
    and ``should_stop`` is polled between them, so a stop request that cannot set the event (a
    signal handler, which must stay lock-free) is noticed within one slice.
    """

    def __init__(
        self,
        period: float,
        clock: Callable[[], float],
        wake_up: threading.Event,
        should_stop: Callable[[], bool],
    ) -> None:
        """Start the schedule now, so the first frame is due immediately."""
        self.period = period
        self.clock = clock
        self.wake_up = wake_up
        self.should_stop = should_stop
        self.last_frame_time = clock()
        self.next_deadline = self.last_frame_time

    def wait_for_next_frame(self) -> tuple[float, float] | None:
        """Sleep until the next frame is due. Returns its time and the delta, or None on shutdown."""
        woken = False
        while not woken and not self.should_stop():
            remaining = self.next_deadline - self.clock()
            if remaining <= 0:
                break
            woken = self.wake_up.wait(min(remaining, MAX_WAIT_SLICE))
        # Clear before the frame is updated: a request raised from here on is served by this frame
        self.wake_up.clear()
        if self.should_stop():
            return None

        now = self.clock()
        delta = now - self.last_frame_time
        self.last_frame_time = now
        if woken or now - self.next_deadline > self.period:
            self.next_deadline = now + self.period
        else:
            self.next_deadline += self.period
        return now, delta


class FpsLog:
    """Logs the measured frame rate at debug level every few seconds."""

    INTERVAL = 5.0

    def __init__(self, start: float) -> None:
        """Start counting at ``start``."""
        self.started = start
        self.frames = 0

    def frame(self, now: float) -> None:
        """Count one frame, and report and restart the count once the interval has passed."""
        self.frames += 1
        if now - self.started >= self.INTERVAL:
            logger.debug("Actual FPS: %.1f", self.frames / (now - self.started))
            self.frames = 0
            self.started = now


def main_loop(
    device: Device,
    screen_manager: ScreenManager,
    config: Config,
    display_type: str,
    heartbeat_path: Path | None = None,
    *,
    clock: Callable[[], float] = time.monotonic,
    wake_event: threading.Event | None = None,
    should_stop: Callable[[], bool] = stop_requested,
) -> None:
    """
    Run frames until shutdown is requested or the window closes.

    Pacing is described on ``FramePacer``. ``clock``, ``wake_event`` and ``should_stop`` are
    injectable for tests.
    """
    size = (config.hardware.SCREEN_WIDTH, config.hardware.SCREEN_HEIGHT)
    pacer = FramePacer(1 / config.app.FPS, clock, wake if wake_event is None else wake_event, should_stop)

    fps_log = FpsLog(pacer.last_frame_time)
    frame_cache = FrameCache()
    last_sent = float("-inf")
    last_heartbeat = float("-inf")

    logger.info("Starting main loop (target FPS: %s)", config.app.FPS)

    # An exception propagates to the caller, which logs it once with its traceback.
    while not should_stop():
        if isinstance(device, ClosableDevice) and device.is_closed():
            logger.info("Display window closed")
            break

        tick = pacer.wait_for_next_frame()
        if tick is None:
            break
        current_time, delta_time = tick

        screen_manager.update(delta_time)
        frame, changed = frame_cache.compose(screen_manager, size)

        if isinstance(device, ScreenTrackingDevice):
            device.set_screen_id(f"screen{screen_manager.current_index + 1}")

        # An unchanged frame is still handed over now and then: the ESP32 firmware drops the
        # link after 30 s of silence, and a reconnected client has nothing on screen yet.
        if changed or current_time - last_sent >= RESEND_INTERVAL:
            device.display(frame)
            last_sent = current_time
        if display_type == "window":
            device.update()

        last_heartbeat = _beat_heartbeat(heartbeat_path, current_time, last_heartbeat)

        fps_log.frame(current_time)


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

    display_type = resolve_display_type(args.display)
    if display_type == "esp32" and not args.esp32_host:
        logger.critical("ESP32 display mode needs a host: set ESP32_HOST or pass --esp32-host")
        sys.exit(1)

    reset_stop_request()
    signal.signal(signal.SIGINT, signal_handler)
    signal.signal(signal.SIGTERM, signal_handler)

    use_gpio = display_type == "raspberry"

    logger.info("=" * 50)
    logger.info("LCD Stats Display Starting")
    logger.info("=" * 50)
    logger.info("Display mode: %s", display_type)
    logger.info("Data: %s", "simulated (demo)" if config.runtime.DEMO else "real")
    logger.info("Python version: %s", platform.python_version())
    if args.esp32_host:
        logger.info("ESP32 host: %s", args.esp32_host)
    for note in config.warnings():
        logger.warning(note)

    providers: Providers | None = None
    input_handler: InputHandler | None = None
    device: Device | None = None
    heartbeat_file = (os.environ if env is None else env).get(HEARTBEAT_ENV)
    exit_code = 0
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
        heartbeat_path = Path(heartbeat_file) if heartbeat_file else None
        main_loop(device, screen_manager, config, display_type, heartbeat_path)
        # The signal handler cannot log (logging takes locks), so the reason is logged here.
        if _signal_received:
            logger.info("Interrupt signal received, shutting down...")

    except KeyboardInterrupt:
        logger.info("Keyboard interrupt received, shutting down...")
    except Exception as error:
        logger.critical("Fatal error: %s", error, exc_info=True)
        exit_code = 1
    finally:
        _shutdown(device, input_handler, providers)

    if exit_code:
        sys.exit(exit_code)


def _shutdown(device: Device | None, input_handler: InputHandler | None, providers: Providers | None) -> None:
    """
    Release everything. Each step runs even if an earlier one fails.

    The display goes first: Docker sends SIGKILL ten seconds after SIGTERM, and the screen must be
    blank by then. Providers come last and are only signalled, their threads are daemons.
    """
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
        try:
            input_handler.close()
        except Exception:
            logger.exception("Could not close the input handler")
    if providers:
        try:
            providers.stop()
        except Exception:
            logger.exception("Could not stop the providers")

    logger.info("LCD Stats Display Stopped")


if __name__ == "__main__":
    main()
