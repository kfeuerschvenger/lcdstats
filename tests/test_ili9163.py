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


@pytest.fixture
def moving_time(driver, monkeypatch):
    now = [1000.0]
    monkeypatch.setattr(driver, "_now", lambda: now[0])
    return now


def make_flaky(spi):
    """Make every full-frame write fail until the returned function is called."""
    original = spi.writebytes2

    def flaky(data):
        if len(data) == 128 * 128 * 2:
            raise OSError("bus error")
        original(data)

    spi.writebytes2 = flaky

    def repair():
        spi.writebytes2 = original

    return repair


def test_a_failed_transfer_does_not_suppress_the_retry(driver, moving_time):
    display = driver.ILI9163()
    spi = FakeSpi.instances[0]
    spi.writes.clear()
    image = Image.new("RGB", (128, 128), (255, 255, 255))

    repair = make_flaky(spi)
    display.display(image)
    repair()
    moving_time[0] += driver.MAX_RETRY_BACKOFF  # the backoff has passed
    display.display(image)
    assert len(frame_writes(spi)) == 1


def test_repeated_failures_are_logged_once_and_back_off(driver, moving_time, caplog):
    display = driver.ILI9163()
    spi = FakeSpi.instances[0]
    attempts = []
    original = spi.writebytes2

    def counting(data):
        if len(data) == 128 * 128 * 2:
            attempts.append(1)
            raise OSError("bus error")
        original(data)

    spi.writebytes2 = counting
    image = Image.new("RGB", (128, 128), (255, 255, 255))
    with caplog.at_level("ERROR", logger="lcdstats"):
        for _ in range(100):  # 100 frames inside the first backoff window
            display.display(image)
        assert len(attempts) == 1
        assert len(caplog.records) == 1

        moving_time[0] += driver.MAX_RETRY_BACKOFF
        display.display(image)  # a second attempt fails, but the log interval has not passed
        assert len(attempts) == 2
        assert len(caplog.records) == 1

        moving_time[0] += driver.ERROR_LOG_INTERVAL
        display.display(image)
        assert len(caplog.records) == 2
        assert "2 failed frames" in caplog.records[1].getMessage()


def test_the_display_recovers_after_the_bus_does(driver, moving_time):
    display = driver.ILI9163()
    spi = FakeSpi.instances[0]
    spi.writes.clear()
    image = Image.new("RGB", (128, 128), (200, 100, 50))
    repair = make_flaky(spi)
    display.display(image)
    repair()
    display.display(image)  # still backing off
    assert not frame_writes(spi)
    moving_time[0] += driver.MAX_RETRY_BACKOFF
    display.display(image)
    assert len(frame_writes(spi)) == 1
    display.display(Image.new("RGB", (128, 128), (50, 100, 200)))  # no backoff left
    assert len(frame_writes(spi)) == 2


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


def test_a_failed_initialisation_does_not_leak_the_gpio_lines(driver, monkeypatch):
    monkeypatch.setattr(FakeSpi, "fail_on_open", True)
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


def window_writes(spi):
    """The CASET and PASET commands joined to the parameter write that follows each."""
    writes = [bytes(w) for w in spi.writes]
    joined = [writes[i] + writes[i + 1] for i, w in enumerate(writes[:-1]) if w in (b"\x2a", b"\x2b")]
    return joined[-2:]


def test_window_parameters_are_sent_as_data(driver):
    display = driver.ILI9163()
    dc = FakeGpio.instances[0]
    spi = FakeSpi.instances[0]
    dc.writes.clear()
    spi.writes.clear()
    display.set_window()
    # DC low for CASET, PASET and RAMWR, high for the two parameter blocks.
    assert dc.writes == [False, True, False, True, False]
    assert spi.writes[0] == b"\x2a"
    assert spi.writes[2] == b"\x2b"
    assert spi.writes[4] == b"\x2c"


def test_the_window_has_no_offset_by_default(driver):
    display = driver.ILI9163()
    spi = FakeSpi.instances[0]
    spi.writes.clear()
    display.set_window()
    assert window_writes(spi) == [bytes([0x2A, 0, 0, 0, 127]), bytes([0x2B, 0, 0, 0, 127])]


def test_the_window_is_shifted_by_the_configured_offsets(driver):
    display = driver.ILI9163(column_offset=2, row_offset=3)
    spi = FakeSpi.instances[0]
    spi.writes.clear()
    display.set_window()
    assert window_writes(spi) == [bytes([0x2A, 0, 2, 0, 129]), bytes([0x2B, 0, 3, 0, 130])]


def test_the_offsets_carry_into_the_high_byte(driver):
    display = driver.ILI9163(column_offset=64, row_offset=0)
    spi = FakeSpi.instances[0]
    spi.writes.clear()
    display.set_window(x0=100, x1=200)
    assert window_writes(spi)[0] == bytes([0x2A, 0, 164, 1, 8])


@pytest.mark.parametrize("name", ["column_offset", "row_offset"])
@pytest.mark.parametrize("value", [-1, 65, True, 2.5, "2", None])
def test_invalid_offsets_are_rejected(driver, name, value):
    with pytest.raises(ValueError):
        driver.ILI9163(**{name: value})
    assert not FakeGpio.instances


def test_the_highest_offsets_and_integral_floats_are_accepted(driver):
    display = driver.ILI9163(column_offset=64.0, row_offset=64)
    assert (display.column_offset, display.row_offset) == (64, 64)


def test_numpy_integer_offsets_are_accepted(driver):
    display = driver.ILI9163(column_offset=np.int64(2), row_offset=np.uint8(3))
    assert (display.column_offset, display.row_offset) == (2, 3)
    assert type(display.column_offset) is int


def test_buffers_have_the_panel_shape(driver):
    display = driver.ILI9163(width=128, height=128)
    assert display.front_buffer.shape == (128, 128)
    assert display.front_buffer.dtype == np.uint16
