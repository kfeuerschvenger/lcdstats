"""Button state machine and screen switching, driven by a fake button and clock."""

import pytest

from config.config import AppConfig
from input_handler import InputHandler
from screen_manager import ScreenManager
from views.screen import Screen


class Button:
    def __init__(self):
        self.down = False

    def __call__(self):
        return self.down


@pytest.fixture
def button():
    return Button()


@pytest.fixture
def handler(button, clock):
    return InputHandler(AppConfig(LONG_PRESS_THRESHOLD=3.0), clock=clock, button_reader=button)


def press(handler, button, clock, seconds, step=0.1):
    """Hold the button for ``seconds`` calling update every ``step``, then release."""
    button.down = True
    handler.update()
    elapsed = 0.0
    while elapsed + step < seconds:
        clock.value += step
        elapsed += step
        handler.update()
    clock.value += seconds - elapsed
    button.down = False
    handler.update()


class TestInputHandler:
    def test_short_press_fires_on_release(self, handler, button, clock):
        press(handler, button, clock, 0.4)
        assert handler.was_button_pressed()
        assert not handler.was_long_press()

    def test_flags_are_consumed(self, handler, button, clock):
        press(handler, button, clock, 0.4)
        assert handler.was_button_pressed()
        assert not handler.was_button_pressed()

    def test_long_press_fires_while_the_button_is_held(self, handler, button, clock):
        button.down = True
        handler.update()
        clock.value += 3.05
        handler.update()
        assert handler.was_long_press()
        assert button.down  # still held

    def test_release_after_a_long_press_is_not_also_a_short_press(self, handler, button, clock):
        press(handler, button, clock, 3.5)
        assert handler.was_long_press()
        assert not handler.was_button_pressed()

    def test_long_press_fires_once_per_hold(self, handler, button, clock):
        button.down = True
        handler.update()
        fired = 0
        for _ in range(100):
            clock.value += 0.1
            handler.update()
            fired += handler.was_long_press()
        assert fired == 1

    def test_bounce_is_ignored(self, handler, button, clock):
        press(handler, button, clock, 0.005)
        assert not handler.was_button_pressed()

    def test_press_duration_is_reported_while_held(self, handler, button, clock):
        assert handler.get_current_press_duration() == 0.0
        button.down = True
        handler.update()
        clock.value += 1.5
        handler.update()
        assert handler.get_current_press_duration() == pytest.approx(1.5)
        assert handler.is_button_pressed()
        button.down = False
        handler.update()
        assert handler.get_current_press_duration() == 0.0

    def test_reset_while_held_ignores_the_rest_of_the_hold(self, handler, button, clock):
        button.down = True
        handler.update()
        clock.value += 3.1
        handler.update()
        assert handler.was_long_press()
        handler.reset_press_state()
        for _ in range(100):
            clock.value += 0.1
            handler.update()
        assert not handler.was_long_press()
        button.down = False
        handler.update()
        assert not handler.was_button_pressed()
        press(handler, button, clock, 0.3)
        assert handler.was_button_pressed()

    def test_keyboard_events_drive_the_same_state_machine(self, clock):
        handler = InputHandler(AppConfig(), clock=clock)
        handler._on_key_press(None)
        handler.update()
        clock.value += 0.3
        handler._on_key_release(None)
        handler.update()
        assert handler.was_button_pressed()

    def test_keyboard_long_press_fires_while_held(self, clock):
        handler = InputHandler(AppConfig(LONG_PRESS_THRESHOLD=3.0), clock=clock)
        handler._on_key_press(None)
        handler.update()
        clock.value += 3.2
        handler.update()
        assert handler.was_long_press()

    def test_a_failing_reader_disables_input_instead_of_crashing(self, clock):
        def broken():
            raise OSError("line gone")

        handler = InputHandler(AppConfig(), clock=clock, button_reader=broken)
        handler.update()
        handler.update()
        assert not handler.was_button_pressed()

    def test_close_is_safe_without_gpio(self, handler):
        handler.close()
        handler.close()


class FakeScreen(Screen):
    def __init__(self, context, name):
        super().__init__(context)
        self.name = name
        self.updates = 0

    def update(self, delta):
        self.updates += 1


@pytest.fixture
def manager(context, handler):
    screens = [FakeScreen(context, name) for name in "abc"]
    return ScreenManager(screens, handler, context.config.app, context.config.visual), screens


class TestScreenManager:
    def test_short_press_moves_to_the_next_screen_and_wraps(self, manager, button, clock, handler):
        sm, _ = manager
        for expected in (1, 2, 0):
            press(handler, button, clock, 0.3)
            sm.update(0.0)
            assert sm.current_index == expected

    def test_only_the_visible_screen_updates(self, manager):
        sm, screens = manager
        sm.update(0.1)
        assert [s.updates for s in screens] == [1, 0, 0]

    def test_no_updates_while_the_display_is_off(self, manager, button, clock, handler):
        sm, screens = manager
        press(handler, button, clock, 3.5)
        sm.update(0.1)
        assert not sm.device_on
        before = screens[0].updates
        sm.update(0.1)
        assert screens[0].updates == before

    def test_short_press_wakes_the_display_on_the_first_screen(self, manager):
        sm, _ = manager
        sm.current_index = 2
        sm.device_on = False
        sm.handle_button_press()
        assert sm.device_on
        assert sm.current_index == 0

    def test_requests_from_other_threads_are_applied_on_update(self, manager):
        sm, _ = manager
        sm.request_next_screen()
        assert sm.current_index == 0
        sm.update(0.0)
        assert sm.current_index == 1
