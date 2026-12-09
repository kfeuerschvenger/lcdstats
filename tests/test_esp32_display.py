"""ESP32 client tests against a fake firmware on in-process socket pairs. No network is used."""

import contextlib
import json
import socket
import threading
import time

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
    """The firmware side of one connection."""

    def __init__(self, sock, *, width=128, height=128, fmt="RGB565", endianness="little", reply=True):
        self.sock = sock
        self.width, self.height = width, height
        self.fmt, self.endianness = fmt, endianness
        self.reply = reply
        self.frames: list[tuple[str, bytes]] = []
        self.drop_after_header = False
        self.thread = threading.Thread(target=self.run, daemon=True)

    def send(self, payload):
        self.sock.sendall((json.dumps(payload) + "\n").encode())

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
            self.send(
                {
                    "status": "ready",
                    "code": 0,
                    "width": self.width,
                    "height": self.height,
                    "format": self.fmt,
                    "endianness": self.endianness,
                }
            )
            buffer = bytearray()
            while True:
                header = self.read_line(buffer)
                if header.get("command") != "DISPLAY":
                    continue
                if self.drop_after_header:
                    self.sock.close()
                    return
                if not self.reply:
                    continue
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

    def connector(self, host, port, timeout):
        if self.refuse:
            raise ConnectionRefusedError("refused")
        client, server = socket.socketpair()
        firmware = FakeFirmware(server, **self.firmware_options)
        self.firmwares.append(firmware)
        firmware.thread.start()
        return client


@pytest.fixture(autouse=True)
def fast_timings(monkeypatch):
    monkeypatch.setattr(esp32, "RECONNECT_DELAYS", [0.02])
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
    time.sleep(0.1)
    assert len(harness.firmwares[0].frames) == 1
    display.display(Image.new("RGB", (128, 128), (0, 0, 255)))
    assert wait_until(lambda: len(harness.firmwares[0].frames) == 2)


def test_an_unchanged_frame_is_resent_after_the_keepalive_interval(make_display, monkeypatch):
    monkeypatch.setattr(esp32, "KEEPALIVE_SECONDS", 0.05)
    harness = Harness()
    display = make_display(harness)
    assert wait_until(lambda: display.connected)
    display.display(red())
    assert wait_until(lambda: len(harness.firmwares[0].frames) == 1)
    time.sleep(0.1)
    display.display(red())
    assert wait_until(lambda: len(harness.firmwares[0].frames) == 2)


def test_display_never_blocks_on_a_silent_firmware(make_display, monkeypatch):
    monkeypatch.setattr(esp32, "READY_TIMEOUT", 0.3)
    harness = Harness(reply=False)
    display = make_display(harness)
    assert wait_until(lambda: display.connected)
    started = time.monotonic()
    for shade in range(50):
        display.display(Image.new("RGB", (128, 128), (shade, 0, 0)))
    assert time.monotonic() - started < 0.5


def test_a_dropped_connection_causes_exactly_one_reconnect(make_display, monkeypatch):
    monkeypatch.setattr(esp32, "READY_TIMEOUT", 0.3)
    harness = Harness()
    display = make_display(harness)
    assert wait_until(lambda: display.connected)
    first_generation = display._conn.generation

    harness.firmwares[0].drop_after_header = True
    display.display(red())  # the firmware hangs up mid exchange: sender and receiver both notice
    assert wait_until(lambda: len(harness.firmwares) == 2 and display.connected)
    time.sleep(0.3)  # a duplicate reconnect would show up as a third connection
    assert len(harness.firmwares) == 2
    assert display._conn.generation == first_generation + 1


def test_the_new_connection_starts_with_an_empty_response_queue(make_display):
    harness = Harness()
    display = make_display(harness)
    assert wait_until(lambda: display.connected)
    old = display._conn
    old.responses.put({"status": "ok", "code": 0})  # a stale acknowledgement
    harness.firmwares[0].sock.close()
    assert wait_until(lambda: display.connected and display._conn is not old)
    assert display._conn.responses.empty()


def test_frames_are_dropped_while_disconnected_and_flow_after_reconnect(make_display):
    harness = Harness()
    harness.refuse = True
    display = make_display(harness)
    time.sleep(0.1)
    display.display(red())  # no connection, nothing queued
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
    time.sleep(0.2)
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

    def boom(last):
        raise RuntimeError("callback bug")

    display.on_request_next_screen = boom
    assert wait_until(lambda: display.connected)
    harness.firmwares[0].send({"command": "REQUEST_NEXT_SCREEN", "last": "screen1"})
    time.sleep(0.1)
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
