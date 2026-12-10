"""FakeDisplay's window checks and drawing, with the Tk root and canvas replaced by stubs."""

import tkinter as tk

import pytest
from PIL import Image

from devices import fake_display
from devices.fake_display import FakeDisplay


class StubCanvas:
    def __init__(self, *args, **kwargs):
        self.items = []

    def pack(self):
        pass

    def create_image(self, *args, **kwargs):
        self.items.append((args, kwargs))
        return len(self.items)


class StubPhoto:
    def __init__(self, image):
        self.pasted = []

    def paste(self, image):
        self.pasted.append(image)


class StubRoot:
    def __init__(self, exists=True):
        self.exists = exists

    def title(self, text):
        pass

    def protocol(self, name, handler):
        pass

    def winfo_exists(self):
        if isinstance(self.exists, Exception):
            raise self.exists
        return self.exists


@pytest.fixture
def make_display(monkeypatch):
    monkeypatch.setattr(fake_display.tk, "Canvas", StubCanvas)
    monkeypatch.setattr(fake_display.ImageTk, "PhotoImage", StubPhoto)

    def make(exists=True):
        return FakeDisplay(4, 4, StubRoot(exists))

    return make


class TestWindowExists:
    def test_a_live_window_exists(self, make_display):
        display = make_display(True)
        assert display._window_exists() is True
        assert display.closed is False

    def test_a_destroyed_window_marks_the_display_closed(self, make_display):
        display = make_display(False)
        assert display._window_exists() is False
        assert display.closed is True

    def test_a_tcl_error_marks_the_display_closed(self, make_display):
        display = make_display(tk.TclError("gone"))
        assert display._window_exists() is False
        assert display.closed is True


class TestDraw:
    def test_the_first_frame_creates_the_canvas_item(self, make_display):
        display = make_display()
        display._draw(Image.new("RGB", (4, 4), (255, 0, 0)))
        assert len(display.canvas.items) == 1
        assert display.tk_image is not None

    def test_an_identical_frame_is_skipped(self, make_display):
        display = make_display()
        display._draw(Image.new("RGB", (4, 4), (255, 0, 0)))
        display._draw(Image.new("RGB", (4, 4), (255, 0, 0)))
        assert display.tk_image.pasted == []

    def test_a_changed_frame_updates_the_image_in_place(self, make_display):
        display = make_display()
        display._draw(Image.new("RGB", (4, 4), (255, 0, 0)))
        display._draw(Image.new("RGB", (4, 4), (0, 255, 0)))
        assert len(display.tk_image.pasted) == 1
        assert len(display.canvas.items) == 1

    def test_an_rgba_frame_is_composited_on_black(self, make_display):
        display = make_display()
        display._draw(Image.new("RGBA", (4, 4), (255, 255, 255, 0)))
        assert display._last_frame == bytes(4 * 4 * 3)
