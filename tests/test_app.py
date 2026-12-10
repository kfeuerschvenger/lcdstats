"""Application entry point: exit codes, shutdown order and the main loop's frame handling."""

import signal
import sys
import threading
import time
import types
from dataclasses import replace

import pytest

import stats
from bootstrap import Providers
from config.config import load_config
from devices.device import Device
from providers.poller import Poller

ENV = {"LCDSTATS_DEMO": "true"}


class RecordingDevice(Device):
    def __init__(self, events=None):
        super().__init__(128, 128)
        self.events = [] if events is None else events
        self.frames = []

    def display(self, image):
        self.frames.append(image)

    def clear(self):
        self.events.append("clear")

    def close(self):
        self.events.append("close")


@pytest.fixture(autouse=True)
def clean_stop_state():
    """Start and end every test with no stop request and no pending wake-up."""
    stats.reset_stop_request()
    stats.wake.clear()
    yield
    stats.reset_stop_request()
    stats.wake.clear()


@pytest.fixture
def handlers(monkeypatch):
    """Keep the test process's signal handlers and logging untouched, and record what main installs."""
    installed = {}
    monkeypatch.setattr(stats.signal, "signal", lambda sig, handler: installed.__setitem__(sig, handler))
    monkeypatch.setattr(stats.AppLogger, "setup", lambda **kwargs: None)
    return installed


def stub_providers(monkeypatch):
    """Replace build_providers with the real demo providers, recording every stop call."""
    real = stats.build_providers
    stops = []

    def build(config):
        providers = real(config)
        providers.stop = lambda timeout=0.25: stops.append(timeout)
        return providers

    monkeypatch.setattr(stats, "build_providers", build)
    return stops


class TestExitCode:
    def test_a_fatal_error_cleans_up_and_then_exits_non_zero(self, handlers, monkeypatch):
        device = RecordingDevice()
        stops = stub_providers(monkeypatch)
        monkeypatch.setattr(stats, "setup_device", lambda *args, **kwargs: device)

        def boom(*args, **kwargs):
            raise RuntimeError("display failed")

        monkeypatch.setattr(stats, "main_loop", boom)

        with pytest.raises(SystemExit) as exit_info:
            stats.main(["--display", "window"], ENV)

        assert exit_info.value.code == 1
        assert device.events == ["clear", "close"]
        assert len(stops) == 1

    def test_a_fatal_error_is_logged_once_with_its_traceback(self, handlers, monkeypatch, caplog):
        stub_providers(monkeypatch)
        monkeypatch.setattr(stats, "setup_device", lambda *args, **kwargs: RecordingDevice())

        def boom(*args, **kwargs):
            raise RuntimeError("display failed")

        monkeypatch.setattr(stats, "main_loop", boom)

        with pytest.raises(SystemExit):
            stats.main(["--display", "window"], ENV)

        fatal = [r for r in caplog.records if "display failed" in r.getMessage()]
        assert len(fatal) == 1
        assert fatal[0].exc_info is not None
        assert fatal[0].exc_info[0] is RuntimeError

    def test_a_setup_failure_still_stops_the_providers_and_exits_non_zero(self, handlers, monkeypatch):
        stops = stub_providers(monkeypatch)

        def refuse(*args, **kwargs):
            raise ValueError("no display")

        monkeypatch.setattr(stats, "setup_device", refuse)

        with pytest.raises(SystemExit) as exit_info:
            stats.main(["--display", "window"], ENV)

        assert exit_info.value.code == 1
        assert len(stops) == 1

    def test_a_clean_run_returns_normally(self, handlers, monkeypatch):
        device = RecordingDevice()
        monkeypatch.setattr(stats, "setup_device", lambda *args, **kwargs: device)
        monkeypatch.setattr(stats, "main_loop", lambda *args, **kwargs: None)

        stats.main(["--display", "window"], ENV)

        assert device.events == ["clear", "close"]

    def test_a_keyboard_interrupt_is_not_an_error(self, handlers, monkeypatch):
        device = RecordingDevice()
        monkeypatch.setattr(stats, "setup_device", lambda *args, **kwargs: device)

        def interrupted(*args, **kwargs):
            raise KeyboardInterrupt

        monkeypatch.setattr(stats, "main_loop", interrupted)

        stats.main(["--display", "window"], ENV)

        assert device.events == ["clear", "close"]

    def test_sigterm_ends_the_loop_through_the_normal_shutdown(self, handlers, monkeypatch):
        device = RecordingDevice()
        monkeypatch.setattr(stats, "setup_device", lambda *args, **kwargs: device)

        def deliver_sigterm(*args, **kwargs):
            handlers[signal.SIGTERM](signal.SIGTERM, None)
            assert stats.stop_requested()

        monkeypatch.setattr(stats, "main_loop", deliver_sigterm)

        stats.main(["--display", "window"], ENV)  # returns, so the exit code is 0

        assert signal.SIGINT in handlers
        assert device.events == ["clear", "close"]


class TestEsp32Host:
    def test_esp32_mode_without_a_host_fails_fast(self, handlers, monkeypatch):
        def unexpected(config):
            raise AssertionError("nothing should be built before the host is checked")

        monkeypatch.setattr(stats, "build_providers", unexpected)

        with pytest.raises(SystemExit) as exit_info:
            stats.main(["--display", "esp32"], {**ENV, "ESP32_HOST": ""})

        assert exit_info.value.code == 1

    def test_other_modes_do_not_need_a_host(self, handlers, monkeypatch):
        device = RecordingDevice()
        monkeypatch.setattr(stats, "setup_device", lambda *args, **kwargs: device)
        monkeypatch.setattr(stats, "main_loop", lambda *args, **kwargs: None)

        stats.main(["--display", "window"], {**ENV, "ESP32_HOST": ""})

        assert device.events == ["clear", "close"]

    def test_setup_device_rejects_esp32_without_a_host(self):
        config = load_config(ENV)
        with pytest.raises(ValueError, match="ESP32 host"):
            stats.setup_device(config, "esp32", None, None, None)  # type: ignore[arg-type]

    def test_setup_device_forwards_both_panel_offsets_to_the_driver(self, monkeypatch):
        captured = {}

        class FakeDriver:
            def __init__(self, **kwargs):
                captured.update(kwargs)

        monkeypatch.setitem(sys.modules, "devices.ILI9163", types.SimpleNamespace(ILI9163=FakeDriver))
        config = load_config({**ENV, "PANEL_COLUMN_OFFSET": "2", "PANEL_ROW_OFFSET": "3"})

        device = stats.setup_device(config, "raspberry", None, None)  # type: ignore[arg-type]

        assert isinstance(device, FakeDriver)
        assert (captured["column_offset"], captured["row_offset"]) == (2, 3)

    def test_setup_device_rejects_an_unknown_display(self):
        config = load_config(ENV)
        with pytest.raises(ValueError, match="Unsupported"):
            stats.setup_device(config, "hologram", None, None)  # type: ignore[arg-type]


class TestShutdown:
    def test_the_display_is_cleared_before_the_providers_are_stopped(self):
        order = []

        class Input:
            def close(self):
                order.append("input")

        class Source:
            def stop(self, timeout):
                order.append(("providers", timeout))

        providers = Providers(metrics=Source(), weather=Source(), containers=Source())  # type: ignore[arg-type]
        stats._shutdown(RecordingDevice(order), Input(), providers)  # type: ignore[arg-type]

        assert order[:3] == ["clear", "close", "input"]
        assert [entry[0] for entry in order[3:]] == ["providers"] * 3
        assert all(entry[1] <= 0.5 for entry in order[3:])  # three sources stay well under Docker's 10 s

    def test_every_step_runs_even_if_an_earlier_one_fails(self):
        ran = []

        class BrokenDevice(Device):
            def clear(self):
                ran.append("clear")
                raise OSError("bus error")

            def close(self):
                ran.append("close")
                raise OSError("bus error")

        class BrokenInput:
            def close(self):
                ran.append("input")
                raise RuntimeError("gpio")

        class BrokenProviders:
            def stop(self):
                ran.append("providers")
                raise RuntimeError("thread")

        stats._shutdown(BrokenDevice(1, 1), BrokenInput(), BrokenProviders())  # type: ignore[arg-type]

        assert ran == ["clear", "close", "input", "providers"]

    def test_a_poller_stuck_in_a_request_does_not_hold_the_shutdown(self):
        release = threading.Event()
        started = threading.Event()

        def stuck() -> float:
            started.set()
            release.wait(10)
            return 1.0

        poller = Poller("stuck", stuck)
        poller.start()
        assert started.wait(2.0)
        try:
            begin = time.monotonic()
            poller.stop(0.1)
            assert time.monotonic() - begin < 1.0
        finally:
            release.set()


class FakeManager:
    """Just enough of a screen manager for the main loop."""

    current_index = 0

    def __init__(self, key, updates_before_shutdown=20):
        self.key = key
        self.updates = 0
        self.draws = 0
        self.limit = updates_before_shutdown

    def update(self, delta):
        self.updates += 1
        if self.updates >= self.limit:
            stats.shutdown.set()

    def cache_key(self):
        if callable(self.key):
            return self.key(self.updates)
        return self.key

    def draw(self, draw, image):
        self.draws += 1


class TestMainLoop:
    @pytest.fixture
    def fast_config(self):
        config = load_config(ENV)
        return replace(config, app=replace(config.app, FPS=1000))

    def test_an_unchanged_screen_is_composed_and_sent_once(self, fast_config, monkeypatch):
        monkeypatch.setattr(stats, "RESEND_INTERVAL", 1000.0)
        manager, device = FakeManager(("static",)), RecordingDevice()

        stats.main_loop(device, manager, fast_config, "esp32")

        assert manager.updates == 20  # the loop ran to the end
        assert manager.draws == 1
        assert len(device.frames) == 1

    def test_an_unchanged_frame_is_resent_after_the_resend_interval(self, fast_config, monkeypatch):
        monkeypatch.setattr(stats, "RESEND_INTERVAL", 0.0)
        manager, device = FakeManager(("static",)), RecordingDevice()

        stats.main_loop(device, manager, fast_config, "esp32")

        assert manager.draws == 1  # composed once
        assert len(device.frames) == manager.updates  # but handed to the device for the keepalive

    def test_a_changing_key_composes_and_sends_every_frame(self, fast_config, monkeypatch):
        monkeypatch.setattr(stats, "RESEND_INTERVAL", 1000.0)
        manager, device = FakeManager(lambda updates: ("tick", updates)), RecordingDevice()

        stats.main_loop(device, manager, fast_config, "esp32")

        assert manager.draws == manager.updates
        assert len(device.frames) == manager.updates

    def test_a_screen_without_a_key_is_never_reused(self, fast_config, monkeypatch):
        monkeypatch.setattr(stats, "RESEND_INTERVAL", 1000.0)
        manager, device = FakeManager(None), RecordingDevice()

        stats.main_loop(device, manager, fast_config, "esp32")

        assert manager.draws == manager.updates
        assert len(device.frames) == manager.updates

    def test_the_heartbeat_file_is_touched_and_throttled(self, fast_config, monkeypatch, tmp_path):
        monkeypatch.setattr(stats, "HEARTBEAT_INTERVAL", 1000.0)
        touches = []
        real_touch = stats.touch_heartbeat
        monkeypatch.setattr(stats, "touch_heartbeat", lambda path: (touches.append(path), real_touch(path)))
        heartbeat = tmp_path / "heartbeat"

        stats.main_loop(RecordingDevice(), FakeManager(("k",)), fast_config, "esp32", heartbeat)

        assert heartbeat.exists()
        assert touches == [heartbeat]

    def test_an_unwritable_heartbeat_does_not_stop_the_loop(self, fast_config, tmp_path):
        manager = FakeManager(("k",))

        stats.main_loop(RecordingDevice(), manager, fast_config, "esp32", tmp_path / "missing" / "heartbeat")

        assert manager.updates == 20


class FakeClock:
    """A monotonic clock that only moves when the fake event waits or a test advances it."""

    def __init__(self):
        self.now = 1000.0

    def __call__(self):
        return self.now


class FakeWake:
    """
    Stands in for the loop's wake event. ``wait`` advances the clock instead of sleeping.

    ``oversleep`` models the lateness of a real sleep. ``interrupt_on`` lists the 1-based wait
    numbers that are cut short, with the fraction of the timeout that elapses before the wake.
    """

    def __init__(self, clock, oversleep=0.0, interrupt_on=None):
        self.clock = clock
        self.oversleep = oversleep
        self.interrupt_on = interrupt_on or {}
        self.waits = 0

    def wait(self, timeout):
        self.waits += 1
        if self.waits in self.interrupt_on:
            self.clock.now += timeout * self.interrupt_on[self.waits]
            return True
        self.clock.now += timeout + self.oversleep
        return False

    def clear(self):
        pass


class TimedManager(FakeManager):
    """Records the clock at every update and can stall one frame to model a slow compose."""

    def __init__(self, clock, frames, stall_at=None, stall=0.0):
        super().__init__(("k",), updates_before_shutdown=frames)
        self.clock = clock
        self.times = []
        self.stall_at = stall_at
        self.stall = stall

    def update(self, delta):
        self.times.append(self.clock.now)
        if self.updates + 1 == self.stall_at:
            self.clock.now += self.stall
        super().update(delta)

    def gaps(self):
        return [later - earlier for earlier, later in zip(self.times, self.times[1:], strict=False)]


class TestFramePacing:
    PERIOD = 1 / 30

    @pytest.fixture
    def config(self):
        config = load_config(ENV)
        return replace(config, app=replace(config.app, FPS=30))

    def run(self, config, manager, clock, wake):
        stats.main_loop(RecordingDevice(), manager, config, "esp32", clock=clock, wake_event=wake)

    def test_a_late_wake_up_does_not_accumulate_into_drift(self, config):
        clock = FakeClock()
        manager = TimedManager(clock, 300)

        self.run(config, manager, clock, FakeWake(clock, oversleep=0.002))

        # Every frame is 2 ms late, but none is later than 2 ms after its own deadline
        for index, time_of in enumerate(manager.times[1:], start=1):
            assert time_of - manager.times[0] == pytest.approx(index * self.PERIOD + 0.002, abs=1e-9)

    def test_an_overrun_restarts_the_schedule_instead_of_bursting(self, config):
        clock = FakeClock()
        manager = TimedManager(clock, 40, stall_at=10, stall=0.5)

        self.run(config, manager, clock, FakeWake(clock))

        gaps = manager.gaps()
        assert max(gaps) == pytest.approx(0.5)  # the stalled frame
        assert min(gaps) == pytest.approx(self.PERIOD, abs=1e-9)  # no frame is shorter than the period

    def test_a_next_screen_request_wakes_the_loop_early(self, config):
        clock = FakeClock()
        manager = TimedManager(clock, 12)

        self.run(config, manager, clock, FakeWake(clock, interrupt_on={4: 0.25}))

        gaps = manager.gaps()
        assert gaps[3] == pytest.approx(self.PERIOD * 0.25)
        assert gaps[:3] == pytest.approx([self.PERIOD] * 3)
        assert gaps[4:] == pytest.approx(
            [self.PERIOD] * len(gaps[4:])
        )  # the schedule restarts from the early frame

    def test_a_shutdown_is_noticed_by_polling_with_an_injected_event(self):
        config = load_config(ENV)
        config = replace(config, app=replace(config.app, FPS=0.2))  # a 5 s period
        manager = FakeManager(("k",), updates_before_shutdown=1000)
        timer = threading.Timer(0.1, stats.shutdown.set)

        begin = time.monotonic()
        timer.start()
        stats.main_loop(RecordingDevice(), manager, config, "esp32", wake_event=threading.Event())
        timer.join()

        assert time.monotonic() - begin < 3.0  # a plain sleep would have waited out the 5 s
        assert manager.updates == 1

    def test_the_signal_handler_takes_no_lock(self):
        done = threading.Event()
        # The handler runs on the thread that may hold these locks, so it must not need them
        with stats.shutdown._cond, stats.wake._cond:
            worker = threading.Thread(target=lambda: (stats.signal_handler(signal.SIGTERM, None), done.set()))
            worker.daemon = True
            worker.start()
            finished = done.wait(5.0)
        assert finished
        assert stats.stop_requested()

    def test_a_signal_is_noticed_within_one_wait_slice(self):
        stats_clock = FakeClock()
        waits = []

        class SliceWake(FakeWake):
            def wait(self, timeout):
                waits.append(timeout)
                if len(waits) == 2:
                    stats.signal_handler(signal.SIGINT, None)
                return super().wait(timeout)

        pacer = stats.FramePacer(5.0, stats_clock, SliceWake(stats_clock), stats.stop_requested)
        pacer.next_deadline = stats_clock.now + 5.0

        assert pacer.wait_for_next_frame() is None
        assert max(waits) <= stats.MAX_WAIT_SLICE

    def test_setting_the_shutdown_flag_sets_the_wake_event(self):
        stats.wake.clear()
        stats.shutdown.set()
        assert stats.wake.is_set()
        stats.wake.clear()

    def test_the_esp32_next_screen_callback_wakes_the_loop(self, monkeypatch):
        class FakeClient:
            def __init__(self, *args, **kwargs):
                self.on_request_next_screen = None
                self.on_request_stop_sending = None

        class Manager:
            requests = 0

            def request_next_screen(self):
                self.requests += 1

        monkeypatch.setitem(
            sys.modules, "devices.esp32_wifi_display", types.SimpleNamespace(ESP32WiFiDisplay=FakeClient)
        )
        manager = Manager()
        stats.wake.clear()

        device = stats.setup_device(load_config(ENV), "esp32", None, manager, "192.0.2.1")  # type: ignore[arg-type]
        device.on_request_next_screen("screen1")  # type: ignore[attr-defined]

        assert manager.requests == 1
        assert stats.wake.is_set()
        stats.wake.clear()
