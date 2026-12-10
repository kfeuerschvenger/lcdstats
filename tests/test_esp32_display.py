"""ESP32 client tests against a fake firmware on in-process socket pairs. No network is used."""

import contextlib
import json
import logging
import socket
import threading
import time
import types

import pytest
from PIL import Image

from devices import esp32_wifi_display as esp32
from devices.esp32_wifi_display import ESP32WiFiDisplay


def wait_until(predicate, timeout=3.0):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if predicate():
            return True
        time.sleep(0.01)
    return predicate()


class FakeFirmware:
    """
    The firmware side of one connection.

    ``protocol`` is the version advertised in the handshake. None models a firmware from before the
    version existed: no field in the handshake, and a ``ready`` reply to every header.
    """

    def __init__(
        self, sock, *, width=128, height=128, fmt="RGB565", endianness="little", reply=True, protocol=2
    ):
        self.sock = sock
        self.width, self.height = width, height
        self.fmt, self.endianness = fmt, endianness
        self.reply = reply
        self.protocol = protocol
        self.headers: list[dict] = []
        self.error_code: int | None = None
        self.frames: list[tuple[str, bytes]] = []
        self.drop_after_header = False
        self.thread = threading.Thread(target=self.run, daemon=True)

    def send(self, payload):
        self.sock.sendall((json.dumps(payload) + "\n").encode())

    def hang_up(self):
        """
        Drop the connection from outside the firmware thread.

        On Linux, close() does not release a socket another thread is blocked on in recv(), so the
        peer would never see the hang up. shutdown() sends the FIN and wakes that recv().
        """
        with contextlib.suppress(OSError):
            self.sock.shutdown(socket.SHUT_RDWR)
        with contextlib.suppress(OSError):
            self.sock.close()

    def read_exact(self, count, buffer):
        while len(buffer) < count:
            chunk = self.sock.recv(65536)
            if not chunk:
                raise EOFError
            buffer.extend(chunk)
        data = bytes(buffer[:count])
        del buffer[:count]
        return data

    def read_line(self, buffer):
        while b"\n" not in buffer:
            chunk = self.sock.recv(65536)
            if not chunk:
                raise EOFError
            buffer.extend(chunk)
        line, _, rest = bytes(buffer).partition(b"\n")
        buffer[:] = rest
        return json.loads(line)

    def run(self):
        try:
            handshake = {
                "status": "ready",
                "code": 0,
                "width": self.width,
                "height": self.height,
                "format": self.fmt,
                "endianness": self.endianness,
            }
            if self.protocol is not None:
                handshake["protocol"] = self.protocol
            self.send(handshake)
            buffer = bytearray()
            while True:
                header = self.read_line(buffer)
                if header.get("command") != "DISPLAY":
                    continue
                self.headers.append(header)
                if self.drop_after_header:
                    self.sock.close()
                    return
                if not self.reply:
                    continue
                if self.error_code is not None:
                    # Refuse the frame and leave its payload unread, as the firmware does
                    self.send({"status": "error", "code": self.error_code})
                    while self.sock.recv(65536):
                        pass
                    return
                if header.get("protocol", 1) < 2:
                    self.send({"status": "ready", "code": 0})
                payload = self.read_exact(header["length"], buffer)
                self.frames.append((header["screen_id"], payload))
                self.send({"status": "ok", "code": 0})
        except (EOFError, OSError):
            pass
        finally:
            with contextlib.suppress(OSError):
                self.sock.close()


class Harness:
    """Hands the client one end of a socket pair per connection and runs a firmware on the other."""

    def __init__(self, **firmware_options):
        self.firmware_options = firmware_options
        self.firmwares: list[FakeFirmware] = []
        self.refuse = False
        self.errors: list[Exception] = []  # raised by the next connection attempts, one each
        self.attempts = 0
        self.connect_times: list[float] = []

    def connector(self, host, port, timeout):
        self.attempts += 1
        if self.errors:
            raise self.errors.pop(0)
        if self.refuse:
            raise ConnectionRefusedError("refused")
        client, server = socket.socketpair()
        firmware = FakeFirmware(server, **self.firmware_options)
        self.firmwares.append(firmware)
        self.connect_times.append(time.monotonic())
        firmware.thread.start()
        return client


@pytest.fixture(autouse=True)
def fast_timings(monkeypatch):
    monkeypatch.setattr(esp32, "RECONNECT_DELAYS", [0.02])
    monkeypatch.setattr(esp32, "MIN_RECONNECT_DELAY", 0.01)
    monkeypatch.setattr(esp32, "RETRY_DELAY", 0.01)
    monkeypatch.setattr(esp32, "RECEIVE_POLL", 0.05)


@pytest.fixture
def make_display():
    created = []

    def factory(harness, **kwargs):
        display = ESP32WiFiDisplay("192.0.2.1", connector=harness.connector, **kwargs)
        created.append(display)
        return display

    yield factory
    for display in created:
        display.close()


def red(size=(128, 128)):
    return Image.new("RGB", size, (255, 0, 0))


def blue(size=(128, 128)):
    return Image.new("RGB", size, (0, 0, 255))


RED_FIRST_BYTES = bytes([0x00, 0xF8])
BLUE_FIRST_BYTES = bytes([0x1F, 0x00])


def sent_colors(firmware):
    """The first two payload bytes of every frame the firmware received, in order."""
    return [payload[:2] for _, payload in list(firmware.frames)]


def test_a_frame_arrives_as_little_endian_rgb565_with_its_screen_id(make_display):
    harness = Harness()
    display = make_display(harness)
    assert wait_until(lambda: display.connected)
    display.set_screen_id("screen3")
    display.display(red())
    assert wait_until(lambda: harness.firmwares[0].frames)
    screen_id, payload = harness.firmwares[0].frames[0]
    assert screen_id == "screen3"
    assert len(payload) == 128 * 128 * 2
    assert payload[:2] == bytes([0x00, 0xF8])  # 0xF800, little-endian


def test_an_identical_frame_is_not_sent_again_but_a_changed_one_is(make_display):
    harness = Harness()
    display = make_display(harness)
    assert wait_until(lambda: display.connected)
    display.display(red())
    assert wait_until(lambda: len(harness.firmwares[0].frames) == 1)
    for _ in range(5):
        display.display(red())
    # Frames go out in order, so once the blue one has arrived any duplicate red would show before it
    display.display(blue())
    assert wait_until(lambda: len(harness.firmwares[0].frames) >= 2)
    assert wait_until(lambda: not display._sending and display._pending is None)
    assert sent_colors(harness.firmwares[0]) == [RED_FIRST_BYTES, BLUE_FIRST_BYTES]


def test_an_unchanged_frame_is_resent_after_the_keepalive_interval(make_display, monkeypatch):
    monkeypatch.setattr(esp32, "KEEPALIVE_SECONDS", 0.05)
    harness = Harness()
    display = make_display(harness)
    assert wait_until(lambda: display.connected)
    display.display(red())
    assert wait_until(lambda: len(harness.firmwares[0].frames) == 1)

    def resubmit_and_count():
        display.display(red())
        return len(harness.firmwares[0].frames) == 2

    assert wait_until(resubmit_and_count)


def test_display_never_blocks_on_a_silent_firmware(make_display, monkeypatch):
    monkeypatch.setattr(esp32, "ACK_TIMEOUT", 0.3)
    harness = Harness(reply=False)
    display = make_display(harness)
    assert wait_until(lambda: display.connected)
    started = time.monotonic()
    for shade in range(50):
        display.display(Image.new("RGB", (128, 128), (shade, 0, 0)))
    assert time.monotonic() - started < 0.5


def test_a_dropped_connection_causes_exactly_one_reconnect(make_display, monkeypatch):
    monkeypatch.setattr(esp32, "ACK_TIMEOUT", 0.3)
    harness = Harness()
    display = make_display(harness)
    assert wait_until(lambda: display.connected)
    first_generation = display._conn.generation

    harness.firmwares[0].drop_after_header = True
    display.display(red())  # the firmware hangs up mid exchange: sender and receiver both notice
    assert wait_until(lambda: len(harness.firmwares) == 2 and display.connected)

    # A frame delivered on the new connection proves the supervisor is idle again. A duplicate
    # reconnect would have replaced this connection and shown up as a third firmware.
    display.display(blue())
    assert wait_until(lambda: harness.firmwares[1].frames)
    assert len(harness.firmwares) == 2
    assert display._conn.generation == first_generation + 1


def test_the_new_connection_starts_with_an_empty_response_queue(make_display):
    harness = Harness()
    display = make_display(harness)
    assert wait_until(lambda: display.connected)
    old = display._conn
    old.responses.put({"status": "ok", "code": 0})  # a stale acknowledgement
    harness.firmwares[0].hang_up()
    assert wait_until(lambda: display.connected and display._conn is not old)
    assert display._conn.responses.empty()


def test_frames_are_dropped_while_disconnected_and_flow_after_reconnect(make_display):
    harness = Harness()
    harness.refuse = True
    display = make_display(harness)
    assert wait_until(lambda: harness.attempts >= 2)  # the supervisor has retried and failed
    display.display(red())  # no connection, nothing queued
    assert display._pending is None
    assert display._submitted is None
    harness.refuse = False
    assert wait_until(lambda: display.connected)
    display.display(red())
    assert wait_until(lambda: harness.firmwares and harness.firmwares[0].frames)


@pytest.mark.parametrize(
    "options",
    [{"fmt": "RGB888"}, {"endianness": "big"}, {"width": 0}],
)
def test_an_incompatible_handshake_is_rejected(make_display, options):
    harness = Harness(**options)
    display = make_display(harness, reconnect_indefinitely=False)
    assert wait_until(lambda: len(harness.firmwares) == 1)
    # With reconnects disabled the supervisor ends after the rejected handshake
    assert wait_until(lambda: not display._supervisor.is_alive())
    assert not display.connected
    assert len(harness.firmwares) == 1  # reconnect_indefinitely=False stops after one attempt


def test_frames_are_resized_to_the_device_size(make_display):
    harness = Harness(width=64, height=32)
    display = make_display(harness)
    assert wait_until(lambda: display.connected)
    assert (display.device_width, display.device_height) == (64, 32)
    display.display(red())
    assert wait_until(lambda: harness.firmwares[0].frames)
    assert len(harness.firmwares[0].frames[0][1]) == 64 * 32 * 2


def test_firmware_commands_reach_the_callbacks(make_display):
    harness = Harness()
    display = make_display(harness)
    seen = []
    display.on_request_next_screen = seen.append
    assert wait_until(lambda: display.connected)
    harness.firmwares[0].send({"command": "REQUEST_NEXT_SCREEN", "last": "screen2"})
    assert wait_until(lambda: seen == ["screen2"])


def test_a_failing_callback_does_not_kill_the_receiver(make_display):
    harness = Harness()
    display = make_display(harness)
    calls = []

    def boom(last):
        calls.append(last)
        raise RuntimeError("callback bug")

    display.on_request_next_screen = boom
    assert wait_until(lambda: display.connected)
    harness.firmwares[0].send({"command": "REQUEST_NEXT_SCREEN", "last": "screen1"})
    assert wait_until(lambda: calls == ["screen1"])
    # The receiver survived the exception if it still delivers the next command
    harness.firmwares[0].send({"command": "REQUEST_NEXT_SCREEN", "last": "screen2"})
    assert wait_until(lambda: calls == ["screen1", "screen2"])
    assert display.connected


def test_close_is_idempotent_and_stops_the_threads(make_display):
    harness = Harness()
    display = make_display(harness)
    assert wait_until(lambda: display.connected)
    display.close()
    display.close()
    assert not display.connected
    assert wait_until(lambda: not any(t.is_alive() for t in display._threads), timeout=3.0)


def test_the_chunk_size_is_honored(make_display):
    harness = Harness()
    display = make_display(harness, chunk_size=1000)
    assert wait_until(lambda: display.connected)
    display.display(red())
    assert wait_until(lambda: harness.firmwares[0].frames)
    assert len(harness.firmwares[0].frames[0][1]) == 128 * 128 * 2


def test_a_missing_ready_response_reconnects_instead_of_retrying_on_the_same_stream(
    make_display, monkeypatch
):
    monkeypatch.setattr(esp32, "READY_TIMEOUT", 0.2)
    harness = Harness(reply=False, protocol=None)
    display = make_display(harness)
    assert wait_until(lambda: display.connected)
    display.display(red())
    assert wait_until(lambda: len(harness.firmwares) >= 2)


def test_a_missing_ack_reconnects_instead_of_retrying_on_the_same_stream(make_display, monkeypatch):
    monkeypatch.setattr(esp32, "ACK_TIMEOUT", 0.2)
    harness = Harness(reply=False)
    display = make_display(harness)
    assert wait_until(lambda: display.connected)
    display.display(red())
    assert wait_until(lambda: len(harness.firmwares) >= 2)


def test_a_stale_ack_cannot_answer_the_next_exchange(make_display, monkeypatch):
    monkeypatch.setattr(esp32, "ACK_TIMEOUT", 0.2)
    harness = Harness(reply=False)
    display = make_display(harness)
    assert wait_until(lambda: display.connected)
    first = display._conn
    first.responses.put({"status": "ok", "code": 0})  # left over from an earlier exchange
    display.display(red())
    # Were the stale status accepted, the frame would count as delivered. Drained, the client
    # waits for a fresh ack, times out and reconnects.
    assert wait_until(lambda: display.connected and display._conn is not first)


def test_stale_responses_cannot_answer_the_next_exchange(make_display, monkeypatch):
    monkeypatch.setattr(esp32, "READY_TIMEOUT", 0.2)
    monkeypatch.setattr(esp32, "ACK_TIMEOUT", 30.0)
    harness = Harness(reply=False, protocol=None)
    display = make_display(harness)
    assert wait_until(lambda: display.connected)
    first = display._conn
    first.responses.put({"status": "ready", "code": 0})  # left over from an earlier exchange
    display.display(red())
    # Were the stale status accepted, the client would send the payload and wait 30 s for the ack.
    # Drained, it waits for a fresh ready, times out and reconnects.
    assert wait_until(lambda: display.connected and display._conn is not first)


def test_a_dropped_frame_does_not_suppress_an_identical_one(make_display, monkeypatch):
    harness = Harness()
    display = make_display(harness)
    assert wait_until(lambda: display.connected)
    monkeypatch.setattr(display, "_send_with_retries", lambda data, screen_id: False)
    display.display(red())
    assert wait_until(lambda: not display._sending and display._pending is None)
    assert display._submitted is None


def test_a_malformed_host_does_not_kill_the_supervisor(make_display):
    harness = Harness()
    harness.errors = [UnicodeError("label empty or too long"), UnicodeError("label empty or too long")]
    display = make_display(harness)
    assert wait_until(lambda: display.connected)
    assert display._supervisor.is_alive()
    assert harness.attempts == 3


def test_an_out_of_range_port_does_not_kill_the_supervisor(make_display):
    harness = Harness()
    harness.errors = [OverflowError("bind(): port must be 0-65535")]
    display = make_display(harness)
    assert wait_until(lambda: display.connected)
    assert display._supervisor.is_alive()
    assert harness.attempts == 2


def test_a_handshake_line_must_arrive_before_the_overall_deadline():
    client, server = socket.socketpair()
    stop = threading.Event()

    def trickle():
        while not stop.is_set():
            with contextlib.suppress(OSError):
                server.sendall(b"x")
            time.sleep(0.02)

    thread = threading.Thread(target=trickle, daemon=True)
    thread.start()
    started = time.monotonic()
    try:
        assert ESP32WiFiDisplay._read_line(client, bytearray(), timeout=0.3, max_length=10_000_000) is None
        assert time.monotonic() - started < 2.0
    finally:
        stop.set()
        thread.join(1.0)
        client.close()
        server.close()


def test_a_handshake_line_has_a_maximum_length():
    client, server = socket.socketpair()
    try:
        server.sendall(b"x" * 500)
        assert ESP32WiFiDisplay._read_line(client, bytearray(), timeout=2.0, max_length=100) is None
    finally:
        client.close()
        server.close()


def test_a_complete_line_is_still_read_and_the_rest_is_kept():
    client, server = socket.socketpair()
    try:
        server.sendall(b'{"a": 1}\nrest')
        buffer = bytearray()
        assert ESP32WiFiDisplay._read_line(client, buffer) == '{"a": 1}'
        assert bytes(buffer) == b"rest"
    finally:
        client.close()
        server.close()


def test_a_closed_client_stops_waiting_without_a_timeout_warning(make_display, caplog):
    harness = Harness(reply=False)
    display = make_display(harness)
    assert wait_until(lambda: display.connected)
    conn = display._conn
    display._closed.set()
    with caplog.at_level(logging.DEBUG):
        assert display._wait_for_response(conn, "ready", 5.0) is None
    assert not [r for r in caplog.records if "Timeout" in r.getMessage()]


def test_a_frame_interrupted_by_close_does_not_report_a_lost_connection(make_display, caplog):
    harness = Harness(reply=False)
    display = make_display(harness)
    assert wait_until(lambda: display.connected)
    conn = display._conn
    display._closed.set()
    with caplog.at_level(logging.DEBUG):
        assert display._send_frame(conn, b"\x00" * 8, "screen") is False
    assert display._conn is conn
    assert not [r for r in caplog.records if "reconnecting" in r.getMessage() or "Timeout" in r.getMessage()]


def test_close_gives_the_final_frame_three_seconds(make_display, monkeypatch):
    harness = Harness()
    display = make_display(harness)
    assert wait_until(lambda: display.connected)
    waits = []
    monkeypatch.setattr(display, "flush", lambda timeout=1.0: waits.append(timeout))
    display.close()
    assert waits == [3.0]


def test_an_unexpected_connector_error_does_not_kill_the_supervisor(make_display):
    harness = Harness()
    harness.errors = [RuntimeError("connector bug")]
    display = make_display(harness)
    assert wait_until(lambda: display.connected)
    assert display._supervisor.is_alive()


def test_a_lost_connection_is_not_retried_before_the_minimum_delay(make_display, monkeypatch):
    monkeypatch.setattr(esp32, "MIN_RECONNECT_DELAY", 0.3)
    harness = Harness()
    display = make_display(harness)
    assert wait_until(lambda: display.connected)
    harness.firmwares[0].hang_up()
    assert wait_until(lambda: len(harness.firmwares) == 2, timeout=5.0)
    assert harness.connect_times[1] - harness.connect_times[0] >= 0.25


def test_finished_receiver_threads_are_pruned(make_display):
    harness = Harness()
    display = make_display(harness)
    assert wait_until(lambda: display.connected)
    for expected in (2, 3, 4):
        harness.firmwares[-1].hang_up()
        assert wait_until(lambda expected=expected: len(harness.firmwares) == expected and display.connected)
    # supervisor, sender, the live receiver and at most one that is still winding down
    assert len(display._threads) <= 4


@pytest.fixture
def clock_offset(monkeypatch):
    """Move the clock of the display module forward without waiting, leaving the global time module alone."""
    offset = [0.0]
    real = time.monotonic
    monkeypatch.setattr(esp32, "time", types.SimpleNamespace(monotonic=lambda: real() + offset[0]))
    return offset


def messages(caplog):
    return [r.getMessage() for r in caplog.records]


def test_a_send_failure_after_the_verbose_window_still_logs_its_cause(make_display, clock_offset, caplog):
    display = make_display(Harness())
    assert wait_until(lambda: display.connected)
    display._restart_log_window()
    display._log_attempt("first attempt")
    clock_offset[0] += esp32.VERBOSE_LOG_DURATION + 1
    conn = display._conn
    conn.sock.close()
    with caplog.at_level(logging.DEBUG):
        assert display._send_frame(conn, b"\x00" * 8, "screen") is False
    assert any(m.startswith("Connection lost during send:") for m in messages(caplog))


def test_the_quiet_line_carries_the_last_real_message(make_display, clock_offset, caplog):
    display = make_display(Harness())
    assert wait_until(lambda: display.connected)
    display._restart_log_window()
    display._log_attempt("first attempt")
    clock_offset[0] += esp32.VERBOSE_LOG_DURATION + 1
    with caplog.at_level(logging.DEBUG):
        display._log_attempt("suppressed")
        clock_offset[0] += esp32.QUIET_LOG_INTERVAL
        display._log_attempt("Connection failed: refused", logging.WARNING)
    assert "suppressed" not in messages(caplog)
    quiet = [r for r in caplog.records if r.getMessage().startswith("Still attempting")]
    assert [r.getMessage() for r in quiet] == [
        "Still attempting to reach the ESP32 (last: Connection failed: refused)"
    ]
    assert quiet[0].levelno == logging.WARNING


def test_a_new_outage_gets_a_fresh_verbose_window(make_display, clock_offset, caplog):
    harness = Harness()
    display = make_display(harness)
    assert wait_until(lambda: display.connected)
    display._restart_log_window()
    display._log_attempt("outage one")
    clock_offset[0] += esp32.VERBOSE_LOG_DURATION + 1
    with caplog.at_level(logging.DEBUG):
        display._log_attempt("outage one, quiet")
        # A connection that stayed up long enough ends the outage
        clock_offset[0] += esp32.STABLE_CONNECTION_SECONDS
        harness.firmwares[0].hang_up()
        assert wait_until(lambda: len(harness.firmwares) == 2 and display.connected, timeout=5.0)
        display._log_attempt("outage two")
    assert "outage one, quiet" not in messages(caplog)
    assert "outage two" in messages(caplog)


def test_a_flapping_firmware_does_not_restart_the_verbose_window(make_display, monkeypatch):
    monkeypatch.setattr(esp32, "MIN_RECONNECT_DELAY", 0.05)
    harness = Harness()
    display = make_display(harness)
    assert wait_until(lambda: display.connected)
    with display._log_lock:
        started = display._window_start
    assert started is not None
    for expected in (2, 3):
        harness.firmwares[-1].hang_up()
        assert wait_until(lambda expected=expected: len(harness.firmwares) == expected and display.connected)
    with display._log_lock:
        assert display._window_start == started


def test_a_normal_close_does_not_report_stopped_reconnection(make_display, monkeypatch, caplog):
    def close_during_start(self, conn, buffer):
        self._closed.set()
        self._connection_lost(conn)
        return False

    monkeypatch.setattr(ESP32WiFiDisplay, "_start_receiver", close_during_start)
    with caplog.at_level(logging.DEBUG):
        display = make_display(Harness(), reconnect_indefinitely=False)
        display._supervisor.join(timeout=3.0)
    assert not display._supervisor.is_alive()
    assert "Stopped reconnection attempts" not in messages(caplog)


def test_a_send_attempt_failure_is_reported_as_an_attempt(make_display, monkeypatch, caplog):
    monkeypatch.setattr(esp32, "RETRY_DELAY", 0.0)
    display = make_display(Harness())
    assert wait_until(lambda: display.connected)
    monkeypatch.setattr(display, "_send_frame", lambda *args: False)
    with caplog.at_level(logging.DEBUG):
        assert display._retry_loop(display._conn, b"", "screen") is None
    assert f"Display send attempt {esp32.MAX_RETRIES}/{esp32.MAX_RETRIES} failed" in messages(caplog)


def test_a_receiver_started_after_close_began_is_never_left_running(make_display, monkeypatch):
    original = ESP32WiFiDisplay._register

    def register_then_close(self, sock, handshake):
        conn = original(self, sock, handshake)
        self._closed.set()
        return conn

    monkeypatch.setattr(ESP32WiFiDisplay, "_register", register_then_close)
    display = make_display(Harness())
    display._supervisor.join(timeout=3.0)
    assert not display._supervisor.is_alive()
    assert not [t for t in display._threads if t.name.startswith("esp32-receiver")]
    assert display._conn is None


def test_the_retry_delay_is_skipped_after_the_last_attempt(make_display, monkeypatch):
    monkeypatch.setattr(esp32, "RETRY_DELAY", 0.123)
    display = make_display(Harness())
    assert wait_until(lambda: display.connected)
    waits = []

    class RecordingEvent(threading.Event):
        def wait(self, timeout=None):
            waits.append(timeout)
            return super().wait(timeout)

    display._closed = RecordingEvent()
    monkeypatch.setattr(display, "_send_frame", lambda *args: False)
    assert display._retry_loop(display._conn, b"", "screen") is None
    assert waits.count(0.123) == esp32.MAX_RETRIES - 1


def test_a_protocol_2_firmware_gets_the_payload_with_no_ready_round_trip(make_display):
    harness = Harness(protocol=2)
    display = make_display(harness)
    assert wait_until(lambda: display.connected)
    assert display._conn.protocol == 2
    display.display(red())
    # The fake firmware never sends "ready" to a protocol 2 header, so a frame that arrives
    # and is acknowledged proves the client did not wait for one
    assert wait_until(lambda: harness.firmwares[0].frames)
    assert wait_until(lambda: display.successful_sends == 1)
    assert harness.firmwares[0].headers[0]["protocol"] == 2


def test_a_firmware_without_a_protocol_field_keeps_the_ready_exchange(make_display):
    harness = Harness(protocol=None)
    display = make_display(harness)
    assert wait_until(lambda: display.connected)
    assert display._conn.protocol == 1
    display.display(red())
    assert wait_until(lambda: display.successful_sends == 1)
    assert "protocol" not in harness.firmwares[0].headers[0]
    assert harness.firmwares[0].frames[0][1][:2] == RED_FIRST_BYTES


def test_a_firmware_ahead_of_the_client_is_spoken_to_at_the_clients_version(make_display):
    harness = Harness(protocol=7)
    display = make_display(harness)
    assert wait_until(lambda: display.connected)
    assert display._conn.protocol == esp32.PROTOCOL_VERSION
    display.display(red())
    assert wait_until(lambda: display.successful_sends == 1)
    assert harness.firmwares[0].headers[0]["protocol"] == esp32.PROTOCOL_VERSION


@pytest.mark.parametrize("advertised", ["2", True, 0, -1, None, 1.5])
def test_an_unusable_protocol_field_means_version_1(make_display, advertised):
    harness = Harness(protocol=advertised)
    display = make_display(harness)
    assert wait_until(lambda: display.connected)
    assert display._conn.protocol == 1


def test_a_refused_pipelined_frame_drops_the_connection_with_its_unread_payload(make_display):
    harness = Harness()
    display = make_display(harness)
    assert wait_until(lambda: display.connected)
    harness.firmwares[0].error_code = esp32.CODE_BAD_FORMAT
    display.display(red())
    # Retrying on this stream would send a header into the middle of the unread payload
    assert wait_until(lambda: len(harness.firmwares) == 2 and display.connected)
    assert len(harness.firmwares[0].headers) == 1
