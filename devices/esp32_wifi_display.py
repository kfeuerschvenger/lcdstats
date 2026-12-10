"""
ESP32 WiFi display client.

Threads and ownership:

* the supervisor thread is the only place that opens connections, with backoff;
* each connection has its own receiver thread, response queue and generation, so a late
  event from an old connection can never tear down a new one;
* one sender thread transmits the most recent frame, so a slow link drops frames instead
  of stalling the render loop.

The protocol has no authentication: anyone who can reach the port can draw on the display,
so keep the ESP32 on a trusted network.
"""

import contextlib
import json
import logging
import select
import socket
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from queue import Empty, Queue
from typing import Any

from PIL import Image

from devices.device import Device
from logger import get_logger
from utils.rgb565 import pack_rgb565, rgb565_to_bytes

logger = get_logger("ESP32")

# Protocol constants
CODE_OK = 0
CODE_BAD_FORMAT = 1
CODE_AUTH_FAILED = 2
CODE_FRAGMENT_MISSING = 3
CODE_INTERNAL_ERROR = 4

# Protocol versions. Version 1 is the original exchange: header, a ``ready`` reply, payload, ``ok``.
# Version 2 drops the ``ready`` round trip: header and payload go out back to back and only the
# ``ok`` is awaited. The firmware advertises its version in the handshake (``protocol``, absent in
# version 1) and the client uses the highest one both sides speak.
PROTOCOL_VERSION = 2
PIPELINED_PROTOCOL = 2

# Timeouts and retry configuration
HANDSHAKE_TIMEOUT = 5.0
# The handshake is a short JSON object, anything longer is not the firmware
MAX_LINE_BYTES = 4096
READY_TIMEOUT = 10.0
ACK_TIMEOUT = 10.0
# Applies to connect, send and the handshake read, never to the receiver poll
IO_TIMEOUT = 10.0
RECEIVE_POLL = 1.0
RETRY_DELAY = 0.5
MAX_RETRIES = 3
CHUNK_SIZE = 4096

# The firmware drops to DISCONNECTED after 30 s without data (CONNECTION_TIMEOUT in config.h),
# so an unchanged frame is still resent at this interval.
KEEPALIVE_SECONDS = 5.0

# Reconnection backoff
RECONNECT_DELAYS = [1.0, 2.0, 5.0, 10.0, 15.0]
# Floor for the wait after any lost connection or failed attempt
MIN_RECONNECT_DELAY = 0.5
# A connection must last this long before the backoff resets
STABLE_CONNECTION_SECONDS = 5.0

# Upper bound for joining every thread in close()
# Time to deliver the final clear frame. With the join below it stays well under Docker's 10 s grace.
CLOSE_FLUSH_SECONDS = 3.0
CLOSE_JOIN_SECONDS = 2.0

# Logging throttle
# 5 minutes of verbose logging
VERBOSE_LOG_DURATION = 300.0
# Log every 1 hour when quiet
QUIET_LOG_INTERVAL = 3600.0

Connector = Callable[[str, int, float], socket.socket]


def default_connector(host: str, port: int, timeout: float) -> socket.socket:
    """Open a TCP connection."""
    return socket.create_connection((host, port), timeout=timeout)


def _receive_more(sock: socket.socket, buffer: bytearray, deadline: float) -> bool:
    """Append one chunk to ``buffer``. False on timeout, socket error or end of stream."""
    remaining = deadline - time.monotonic()
    if remaining <= 0:
        return False
    try:
        sock.settimeout(remaining)
        chunk = sock.recv(1024)
    except OSError:
        return False
    buffer.extend(chunk)
    return bool(chunk)


@dataclass(eq=False)
class _Connection:
    """One live connection. Identity, not equality, tells connections apart."""

    sock: socket.socket
    generation: int
    width: int
    height: int
    protocol: int = 1
    responses: Queue[dict[str, Any]] = field(default_factory=Queue)


class ESP32WiFiDisplay(Device):
    """WiFi display client for the ESP32 firmware."""

    def __init__(
        self,
        host: str,
        port: int = 8080,
        width: int = 128,
        height: int = 128,
        reconnect_indefinitely: bool = True,
        chunk_size: int = CHUNK_SIZE,
        connector: Connector = default_connector,
    ) -> None:
        """Start connecting in the background. ``display`` never blocks on the network."""
        super().__init__(width, height)
        self.host = host
        self.port = port
        self.chunk_size = chunk_size
        self.reconnect_indefinitely = reconnect_indefinitely
        self._connector = connector

        # Callbacks, invoked on the receiver thread
        self.on_request_next_screen: Callable[[str], None] | None = None
        self.on_request_stop_sending: Callable[[], None] | None = None

        self.last_screen_id = "screen1"
        self.successful_sends = 0
        self.failed_sends = 0

        self._conn: _Connection | None = None
        self._conn_lock = threading.Lock()
        self._generation = 0
        self._closed = threading.Event()
        # Set when the connection is lost
        self._wake = threading.Event()

        # Supervisor state, only touched by the supervisor thread
        self._attempt = 0
        self._connected_at: float | None = None

        # Latest frame handoff between display() and the sender thread
        self._cond = threading.Condition()
        self._submitted: tuple[bytes, str] | None = None
        self._submitted_at = 0.0
        self._pending: tuple[bytes, str] | None = None
        self._sending = False

        # Throttle for connection attempt logs, shared by the supervisor and the sender threads
        self._log_lock = threading.Lock()
        self._window_start: float | None = None
        self._last_quiet_log = 0.0
        self._last_level = logging.INFO

        logger.info("Initializing ESP32 WiFi Display client for %s:%s", host, port)
        self._supervisor = threading.Thread(target=self._supervise, name="esp32-supervisor", daemon=True)
        self._sender = threading.Thread(target=self._sender_loop, name="esp32-sender", daemon=True)
        self._threads = [self._supervisor, self._sender]
        # Both threads are listed before either runs, so a pruning supervisor never sees an unstarted one
        self._sender.start()
        self._supervisor.start()

    # =========================================================================
    # CONNECTION STATE
    # =========================================================================

    @property
    def connected(self) -> bool:
        """True while a handshaken connection is open."""
        return self._conn is not None

    @property
    def handshake_done(self) -> bool:
        """True while a handshaken connection is open."""
        return self._conn is not None

    @property
    def device_width(self) -> int | None:
        """Width reported by the firmware."""
        conn = self._conn
        return conn.width if conn else None

    @property
    def device_height(self) -> int | None:
        """Height reported by the firmware."""
        conn = self._conn
        return conn.height if conn else None

    def _current(self) -> _Connection | None:
        with self._conn_lock:
            return self._conn

    def _is_current(self, conn: _Connection) -> bool:
        with self._conn_lock:
            return self._conn is conn

    def _log_attempt(self, message: str, level: int = logging.INFO) -> None:
        """
        Log connection attempts verbosely for the first ``VERBOSE_LOG_DURATION`` of an outage, then
        once an hour with the latest message, at the level of that message. The window restarts
        once a connection has proven stable, so every outage is reported in full while a firmware
        that handshakes and then drops the link cannot flood the log.
        """
        now = time.monotonic()
        with self._log_lock:
            self._last_level = level
            if self._window_start is None:
                self._window_start = now
                self._last_quiet_log = now
            if now - self._window_start < VERBOSE_LOG_DURATION:
                quiet = None
            elif now - self._last_quiet_log >= QUIET_LOG_INTERVAL:
                self._last_quiet_log = now
                quiet = f"Still attempting to reach the ESP32 (last: {message})"
            else:
                return
        if quiet is None:
            logger.log(level, message)
        else:
            logger.log(level, "%s", quiet)

    def _restart_log_window(self) -> None:
        """Give the next outage its own verbose window."""
        with self._log_lock:
            self._window_start = None

    # =========================================================================
    # SUPERVISOR
    # =========================================================================

    def _supervise(self) -> None:
        """
        Keep a connection open: connect, wait until it is lost, back off, repeat.

        The backoff grows with every failed attempt and every connection lost, and only resets
        once a connection has stayed up for ``STABLE_CONNECTION_SECONDS``. A lost connection is
        never retried sooner than ``MIN_RECONNECT_DELAY``, so a firmware that accepts and hangs up
        cannot be hammered.
        """
        while not self._closed.is_set():
            try:
                if self._current() is not None:
                    self._wake.wait()
                    self._wake.clear()
                elif self._reconnect_step():
                    return
            except Exception:
                # Last resort: without a supervisor the display would never reconnect
                logger.exception("Unexpected error in the ESP32 supervisor")
                if self._closed.wait(max(MIN_RECONNECT_DELAY, RECONNECT_DELAYS[-1])):
                    return

    def _reconnect_step(self) -> bool:
        """Handle a missing connection: notice a loss, try to connect, or back off. True means stop."""
        if self._connected_at is not None:
            if time.monotonic() - self._connected_at >= STABLE_CONNECTION_SECONDS:
                self._attempt = 0
                self._restart_log_window()
            self._connected_at = None
        elif self._connect():
            self._connected_at = time.monotonic()
            return False
        elif not self.reconnect_indefinitely:
            if not self._closed.is_set():
                logger.info("Stopped reconnection attempts")
            return True
        return self._wait_to_reconnect()

    def _wait_to_reconnect(self) -> bool:
        """Sleep for the current backoff step. True when the display was closed meanwhile."""
        step = RECONNECT_DELAYS[min(self._attempt, len(RECONNECT_DELAYS) - 1)]
        delay = max(MIN_RECONNECT_DELAY, step)
        self._attempt += 1
        self._log_attempt(f"Reconnecting in {delay:.1f}s (attempt {self._attempt})")
        return self._closed.wait(delay)

    def _connect(self) -> bool:
        """Open a connection, validate the handshake and start its receiver."""
        opened = self._open_socket()
        conn = self._register(opened[0], opened[1]) if opened else None
        if conn is None or opened is None or not self._start_receiver(conn, opened[2]):
            return False

        self.successful_sends = 0
        self.failed_sends = 0
        logger.info("Connected: device %sx%s RGB565 little-endian", conn.width, conn.height)
        return True

    def _start_receiver(self, conn: _Connection, buffer: bytearray) -> bool:
        """Start the receiver of ``conn``. False, with the connection dropped, when the display is closing."""
        receiver = threading.Thread(
            target=self._receiver_loop,
            args=(conn, buffer),
            name=f"esp32-receiver-{conn.generation}",
            daemon=True,
        )
        # close() snapshots the threads under the same lock, so a receiver is either listed and
        # started before the snapshot or never started
        with self._conn_lock:
            closing = self._closed.is_set()
            if not closing:
                # Receivers of finished connections would otherwise pile up for as long as the client lives
                self._threads = [t for t in self._threads if t.is_alive()] + [receiver]
                receiver.start()
        if closing:
            self._connection_lost(conn)
        return not closing

    def _open_socket(self) -> tuple[socket.socket, dict[str, Any], bytearray] | None:
        """Connect and read the handshake. The socket is closed again when either step fails."""
        self._log_attempt(f"Connecting to ESP32 at {self.host}:{self.port}")
        try:
            sock = self._connector(self.host, self.port, HANDSHAKE_TIMEOUT)
        except (OSError, ValueError, OverflowError) as error:
            # A malformed host raises UnicodeError (a ValueError), a port out of range OverflowError
            self._log_attempt(f"Connection failed: {error}", logging.WARNING)
            return None

        buffer = bytearray()
        handshake: dict[str, Any] | None
        try:
            try:
                sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
            except OSError:
                logger.debug("TCP_NODELAY not supported on this socket")
            handshake = self._read_handshake(sock, buffer)
            if handshake is not None:
                sock.settimeout(IO_TIMEOUT)
        except (OSError, ValueError) as error:
            self._log_attempt(f"Handshake failed: {error}", logging.ERROR)
            handshake = None

        if handshake is None:
            sock.close()
            return None
        return sock, handshake, buffer

    def _register(self, sock: socket.socket, handshake: dict[str, Any]) -> _Connection | None:
        """Make the socket the current connection, or close it when the display is closing."""
        with self._conn_lock:
            if self._closed.is_set():
                sock.close()
                return None
            self._generation += 1
            conn = _Connection(
                sock, self._generation, handshake["width"], handshake["height"], handshake["protocol"]
            )
            self._conn = conn
        return conn

    def _read_handshake(self, sock: socket.socket, buffer: bytearray) -> dict[str, Any] | None:
        """Read and validate the firmware's ready message."""
        sock.settimeout(HANDSHAKE_TIMEOUT)
        line = self._read_line(sock, buffer)
        if not line:
            self._log_attempt("No handshake received", logging.ERROR)
            return None

        try:
            data = json.loads(line)
        except json.JSONDecodeError as error:
            self._log_attempt(f"Handshake JSON parse error: {error}", logging.WARNING)
            return None

        return self._validate_handshake(data)

    def _validate_handshake(self, data: object) -> dict[str, Any] | None:
        """Return the display size from a ready message, or None when it is unusable."""
        if not isinstance(data, dict) or data.get("status") != "ready" or data.get("code") != CODE_OK:
            self._log_attempt(f"Invalid handshake: {data}", logging.ERROR)
            return None

        width, height = data.get("width"), data.get("height")
        if not (isinstance(width, int) and isinstance(height, int) and width > 0 and height > 0):
            problem = "Handshake has no usable display size"
        elif data.get("format") != "RGB565" or data.get("endianness") != "little":
            problem = f"Unsupported pixel format {data.get('format')} {data.get('endianness')}"
        else:
            problem = None
        if problem:
            logger.error("%s", problem)
            return None

        if (width, height) != (self.width, self.height):
            logger.warning(
                "Device is %sx%s, frames will be resized from %sx%s", width, height, self.width, self.height
            )
        advertised = data.get("protocol", 1)
        if not isinstance(advertised, int) or isinstance(advertised, bool) or advertised < 1:
            advertised = 1
        return {"width": width, "height": height, "protocol": min(advertised, PROTOCOL_VERSION)}

    @staticmethod
    def _read_line(
        sock: socket.socket,
        buffer: bytearray,
        timeout: float = HANDSHAKE_TIMEOUT,
        max_length: int = MAX_LINE_BYTES,
    ) -> str | None:
        """
        Read one newline-terminated line, keeping any bytes after it in ``buffer``.

        ``timeout`` bounds the whole read, not each receive, so a peer that trickles bytes cannot
        hold the connection attempt open. A line longer than ``max_length`` bytes is refused.
        """
        deadline = time.monotonic() + timeout
        while b"\n" not in buffer:
            if len(buffer) > max_length or not _receive_more(sock, buffer, deadline):
                return None
        line, _, rest = bytes(buffer).partition(b"\n")
        if len(line) > max_length:
            return None
        buffer[:] = rest
        return line.decode("utf-8", errors="replace").strip()

    # =========================================================================
    # RECEIVER
    # =========================================================================

    def _receiver_loop(self, conn: _Connection, buffer: bytearray) -> None:
        """Receive responses for one connection until it ends."""
        logger.debug("Receiver %s started", conn.generation)
        try:
            self._dispatch_lines(conn, buffer)
            while not self._closed.is_set() and self._is_current(conn):
                # select keeps the receive poll from touching the socket timeout that send relies on
                readable, _, _ = select.select([conn.sock], [], [], RECEIVE_POLL)
                if not readable:
                    continue
                chunk = conn.sock.recv(4096)
                if not chunk:
                    if self._is_current(conn):
                        logger.warning("Connection closed by ESP32")
                    break
                buffer.extend(chunk)
                self._dispatch_lines(conn, buffer)
        except (OSError, ValueError) as error:
            if self._is_current(conn):
                logger.warning("Receiver error: %s", error)
        finally:
            self._connection_lost(conn)
            logger.debug("Receiver %s stopped", conn.generation)

    def _dispatch_lines(self, conn: _Connection, buffer: bytearray) -> None:
        """Process every complete line in the buffer."""
        while b"\n" in buffer:
            raw, _, rest = bytes(buffer).partition(b"\n")
            buffer[:] = rest
            line = raw.decode("utf-8", errors="replace").strip()
            if line:
                self._process_response(conn, line)

    def _process_response(self, conn: _Connection, line: str) -> None:
        """Handle a JSON line: firmware commands run callbacks, statuses go to the sender."""
        try:
            data = json.loads(line)
        except json.JSONDecodeError as error:
            logger.warning("JSON parse error: %s... - %s", line[:50], error)
            return
        if not isinstance(data, dict):
            return

        command = data.get("command")
        if command == "REQUEST_NEXT_SCREEN":
            last = data.get("last", "")
            logger.debug("ESP32 requested next screen (last: %s)", last)
            self._run_callback(self.on_request_next_screen, last)
        elif command == "REQUEST_STOP_SENDING":
            logger.debug("ESP32 requested stop sending")
            self._run_callback(self.on_request_stop_sending)
        elif data.get("status"):
            conn.responses.put(data)

    @staticmethod
    def _run_callback(callback: Callable[..., None] | None, *args: str) -> None:
        if callback is None:
            return
        try:
            callback(*args)
        except Exception:
            logger.exception("ESP32 callback failed")

    # =========================================================================
    # SENDER
    # =========================================================================

    def display(self, image: Image.Image) -> None:
        """
        Queue an image for the display. Never blocks on the network.

        Frames are dropped while disconnected, and a frame identical to the last queued one
        is not sent again until the keepalive interval passes. Only the newest frame is kept if
        the link is slower than the loop.
        """
        conn = self._current()
        if conn is None:
            return

        try:
            data = rgb565_to_bytes(pack_rgb565(image, (conn.width, conn.height)))
        except Exception as error:
            logger.exception("Image conversion error: %s", error)
            self._forget_submitted()
            return

        self._enqueue(conn, (data, self.last_screen_id))

    def _enqueue(self, conn: _Connection, frame: tuple[bytes, str]) -> None:
        """Hand the frame to the sender unless it repeats the last one or the connection dropped."""
        now = time.monotonic()
        with self._cond:
            if not self._is_current(conn):
                # The connection dropped while the image was being converted
                self._submitted = None
                return
            if frame == self._submitted and now - self._submitted_at < KEEPALIVE_SECONDS:
                return
            self._submitted = frame
            self._submitted_at = now
            self._pending = frame
            self._cond.notify_all()

    def _sender_loop(self) -> None:
        """Transmit the newest pending frame, one at a time."""
        while True:
            with self._cond:
                while self._pending is None and not self._closed.is_set():
                    self._cond.wait()
                if self._closed.is_set():
                    return
                frame, self._pending = self._pending, None
                self._sending = True
            sent = False
            try:
                sent = self._send_with_retries(*frame)
            except Exception:
                logger.exception("Unexpected error while sending a frame")
            finally:
                with self._cond:
                    if not sent and self._submitted == frame:
                        # A dropped frame must not suppress an identical one that comes next
                        self._submitted = None
                    self._sending = False
                    self._cond.notify_all()

    def _forget_submitted(self) -> None:
        with self._cond:
            self._submitted = None

    def _send_with_retries(self, data: bytes, screen_id: str) -> bool:
        """Send one frame, retrying a few times. Returns True when the firmware accepted it."""
        conn = self._current()
        if conn is None:
            return False

        outcome = self._retry_loop(conn, data, screen_id)
        if outcome is None and not self._closed.is_set():
            logger.error("Display send failed after all retries, reconnecting")
            self._connection_lost(conn)
        return bool(outcome)

    def _retry_loop(self, conn: _Connection, data: bytes, screen_id: str) -> bool | None:
        """Try the exchange up to ``MAX_RETRIES`` times. None means every attempt failed."""
        for attempt in range(1, MAX_RETRIES + 1):
            if self._closed.is_set() or not self._is_current(conn):
                return False
            if self._send_frame(conn, data, screen_id):
                self.successful_sends += 1
                self.failed_sends = 0
                return True
            self.failed_sends += 1
            logger.warning("Display send attempt %s/%s failed", attempt, MAX_RETRIES)
            # A close during the pause ends the next iteration at its first check
            if attempt < MAX_RETRIES:
                self._closed.wait(RETRY_DELAY)
        return None

    @staticmethod
    def _drain_responses(conn: _Connection) -> None:
        """Discard statuses left over from an earlier exchange so they cannot answer this one."""
        while True:
            try:
                conn.responses.get_nowait()
            except Empty:
                return

    def _wait_for_response(self, conn: _Connection, expected: str, timeout: float) -> dict[str, Any] | None:
        """Wait for the ``expected`` status, or an ``error`` status, on this connection."""
        deadline = time.monotonic() + timeout
        while not self._closed.is_set():
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                break
            try:
                response = conn.responses.get(timeout=min(remaining, 0.5))
            except Empty:
                if not self._is_current(conn):
                    return None
                continue
            if response.get("status") in (expected, "error"):
                return response
        if not self._closed.is_set():
            logger.warning("Timeout waiting for %s", expected)
        return None

    def _await_status(
        self, conn: _Connection, status: str, timeout: float, label: str, *, require_ok: bool = False
    ) -> dict[str, Any] | None:
        """
        Wait for a ``status`` response. None means the exchange failed and has been reported.

        Silence leaves the stream in an unknown state: a retry could pair this header with the
        next frame's payload, so the connection is dropped and the client starts over on a fresh one.
        """
        response = self._wait_for_response(conn, status, timeout)
        if response is None:
            if not self._closed.is_set():
                logger.error("No %s response from ESP32, reconnecting", label)
                self._connection_lost(conn)
            return None
        if response.get("status") != status or (require_ok and response.get("code") != CODE_OK):
            logger.error("No %s response from ESP32: %s", label, response)
            return None
        return response

    def _send_frame(self, conn: _Connection, data: bytes, screen_id: str) -> bool:
        """Run the DISPLAY exchange for one frame. Returns True when the firmware accepted it."""
        try:
            return self._exchange(conn, data, screen_id)
        except OSError as error:
            # Never throttled: it is the only record of why an established link was lost
            logger.warning("Connection lost during send: %s", error)
            self._connection_lost(conn)
            return False

    def _exchange(self, conn: _Connection, data: bytes, screen_id: str) -> bool:
        """
        Send the header and the payload and read the completion code.

        With protocol 1 the payload waits for the firmware's ``ready`` reply. With protocol 2 it
        follows the header at once, which saves a network round trip per frame.
        """
        self._drain_responses(conn)
        pipelined = conn.protocol >= PIPELINED_PROTOCOL
        header: dict[str, Any] = {"command": "DISPLAY", "length": len(data), "screen_id": screen_id}
        if pipelined:
            header["protocol"] = conn.protocol
        conn.sock.sendall((json.dumps(header) + "\n").encode("utf-8"))

        if (
            not pipelined
            and self._await_status(conn, "ready", READY_TIMEOUT, "ready", require_ok=True) is None
        ):
            return False

        view = memoryview(data)
        for start in range(0, len(data), self.chunk_size):
            conn.sock.sendall(view[start : start + self.chunk_size])
        logger.debug("Sent %s bytes to ESP32", len(data))

        response = self._await_status(conn, "ok", ACK_TIMEOUT, "completion")
        if response is None:
            if pipelined and self._is_current(conn) and not self._closed.is_set():
                # The firmware refused the header or gave up on the payload: the bytes already
                # on the wire would be read as the next command, so only a new stream is safe
                self._connection_lost(conn)
            return False
        return self._accepted(conn, response.get("code", -1))

    def _accepted(self, conn: _Connection, code: int) -> bool:
        """Interpret the completion code. Fatal codes drop the connection."""
        if code == CODE_OK:
            return True
        if code == CODE_FRAGMENT_MISSING:
            logger.warning("Fragment missing, will retry")
        elif code in (CODE_BAD_FORMAT, CODE_INTERNAL_ERROR, CODE_AUTH_FAILED):
            logger.error("Fatal error code %s, reconnecting", code)
            self._connection_lost(conn)
        else:
            logger.warning("Unknown code %s", code)
        return False

    # =========================================================================
    # TEARDOWN
    # =========================================================================

    def _connection_lost(self, conn: _Connection) -> None:
        """
        Drop a connection. Only the first report for a given connection has any effect, so the
        sender and its receiver can both report the same failure without starting two reconnects.
        """
        with self._conn_lock:
            if self._conn is not conn:
                return
            self._conn = None
        with contextlib.suppress(OSError):
            conn.sock.shutdown(socket.SHUT_RDWR)
        try:
            conn.sock.close()
        except OSError as error:
            logger.debug("Error closing socket: %s", error)
        with self._cond:
            self._submitted = None
            self._pending = None
        self._wake.set()
        logger.info("Connection closed")

    def set_screen_id(self, screen_id: str) -> None:
        """Set the screen ID sent with the next frame."""
        self.last_screen_id = screen_id

    def clear(self) -> None:
        """Clear the display (send black image)."""
        logger.debug("Clearing display")
        self.display(Image.new("RGB", (self.width, self.height), (0, 0, 0)))

    def update(self) -> None:
        """Update method for compatibility, nothing to do for a WiFi display."""

    def flush(self, timeout: float = 1.0) -> None:
        """Wait until the queued frame, if any, has been sent."""
        deadline = time.monotonic() + timeout
        with self._cond:
            while (self._pending is not None or self._sending) and self._current() is not None:
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    return
                self._cond.wait(remaining)

    def close(self) -> None:
        """Send what is queued, close the connection and stop every thread."""
        logger.info("Closing ESP32 WiFi Display connection")
        self.flush(CLOSE_FLUSH_SECONDS)
        self.reconnect_indefinitely = False
        self._closed.set()
        with self._cond:
            self._cond.notify_all()
        self._wake.set()

        conn = self._current()
        if conn is not None:
            self._connection_lost(conn)

        deadline = time.monotonic() + CLOSE_JOIN_SECONDS
        with self._conn_lock:
            threads = tuple(self._threads)
        for thread in threads:
            if thread is not threading.current_thread():
                thread.join(timeout=max(0.0, deadline - time.monotonic()))
        logger.info("ESP32 WiFi Display closed")
