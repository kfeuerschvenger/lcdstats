"""ILI9163 driver tests with fake spidev and periphery modules. No hardware is touched."""

import importlib
import sys
import types

import numpy as np
import pytest
from PIL import Image


class FakeGpio:
    instances: list["FakeGpio"] = []

    def __init__(self, path, pin, direction):
        self.pin = pin
        self.closed = False
        self.writes = []
        FakeGpio.instances.append(self)

    def write(self, value):
        self.writes.append(value)

    def close(self):
        self.closed = True


class FakeSpi:
    instances: list["FakeSpi"] = []
    fail_on_open = False

    def __init__(self):
        self.writes = []
        self.closed = False
        FakeSpi.instances.append(self)

    def open(self, bus, device):
        if FakeSpi.fail_on_open:
            raise OSError("no spi")

    def writebytes2(self, data):
        self.writes.append(bytes(bytearray(data)) if not isinstance(data, bytes) else data)

    def xfer2(self, data):
        raise AssertionError("xfer2 cannot carry a frame, writebytes2 must be used")

    def close(self):
        self.closed = True


@pytest.fixture
def driver(monkeypatch):
    FakeGpio.instances.clear()
    FakeSpi.instances.clear()
    FakeSpi.fail_on_open = False
    monkeypatch.setitem(sys.modules, "periphery", types.SimpleNamespace(GPIO=FakeGpio))
    monkeypatch.setitem(sys.modules, "spidev", types.SimpleNamespace(SpiDev=FakeSpi))
    monkeypatch.setattr("time.sleep", lambda seconds: None)
    sys.modules.pop("devices.ILI9163", None)
    module = importlib.import_module("devices.ILI9163")
    yield module
    sys.modules.pop("devices.ILI9163", None)


def frame_writes(spi):
    return [w for w in spi.writes if len(w) == 128 * 128 * 2]


def test_a_full_frame_is_one_writebytes2_call_in_big_endian(driver):
    display = driver.ILI9163()
    spi = FakeSpi.instances[0]
    spi.writes.clear()
    display.display(Image.new("RGB", (128, 128), (255, 0, 0)))
    frames = frame_writes(spi)
    assert len(frames) == 1
    assert frames[0][:2] == bytes([0xF8, 0x00])


def test_an_identical_frame_is_not_sent_twice(driver):
    display = driver.ILI9163()
    spi = FakeSpi.instances[0]
    spi.writes.clear()
    image = Image.new("RGB", (128, 128), (0, 255, 0))
    display.display(image)
    display.display(image)
    assert len(frame_writes(spi)) == 1
    display.display(Image.new("RGB", (128, 128), (0, 0, 255)))
    assert len(frame_writes(spi)) == 2


def test_a_failed_transfer_does_not_suppress_the_retry(driver):
    display = driver.ILI9163()
    spi = FakeSpi.instances[0]
    spi.writes.clear()
    image = Image.new("RGB", (128, 128), (255, 255, 255))

    original = spi.writebytes2

    def flaky(data):
        if len(data) == 128 * 128 * 2:
            raise OSError("bus error")
        original(data)

    spi.writebytes2 = flaky
    display.display(image)
    spi.writebytes2 = original
    display.display(image)
    assert len(frame_writes(spi)) == 1


def test_close_releases_everything_once(driver):
    display = driver.ILI9163()
    display.close()
    display.close()
    assert FakeSpi.instances[0].closed
    assert len(FakeGpio.instances) == 3
    assert all(gpio.closed for gpio in FakeGpio.instances)
    assert display.spi is None


def test_chip_select_is_released_even_if_the_write_fails(driver):
    display = driver.ILI9163()
    spi = FakeSpi.instances[0]
    cs = display.cs
    spi.writebytes2 = lambda data: (_ for _ in ()).throw(OSError("bus error"))
    with pytest.raises(OSError):
        display._write([0x2C])
    assert cs.writes[-1] is True


def test_a_failed_initialisation_does_not_leak_the_gpio_lines(driver):
    FakeSpi.fail_on_open = True
    with pytest.raises(OSError):
        driver.ILI9163()
    assert len(FakeGpio.instances) == 3
    assert all(gpio.closed for gpio in FakeGpio.instances)


def test_pins_come_from_the_arguments(driver):
    driver.ILI9163(dc_pin=7, rst_pin=8, cs_pin=9)
    assert [g.pin for g in FakeGpio.instances] == [7, 8, 9]


def test_unsupported_rotation_is_rejected(driver):
    with pytest.raises(ValueError):
        driver.ILI9163(rotation=45)
    assert not FakeGpio.instances


def test_buffers_have_the_panel_shape(driver):
    display = driver.ILI9163(width=128, height=128)
    assert display.front_buffer.shape == (128, 128)
    assert display.front_buffer.dtype == np.uint16
