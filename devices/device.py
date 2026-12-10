"""
Base device class with optional methods for specific implementations.
"""

from typing import Protocol, runtime_checkable

from PIL import Image


class Device(object):
    """Base class for display devices."""

    def __init__(self, width: int, height: int) -> None:
        """Initialize the device with a given width and height."""
        self.width = width
        self.height = height

    def update(self) -> None:
        """Update the device. Override in subclasses if needed."""

    def display(self, image: Image.Image) -> None:
        """Display an image. Must be implemented by subclasses."""
        raise NotImplementedError("Subclasses must implement display()")

    def clear(self) -> None:
        """Clear the display. Override in subclasses if needed."""

    def close(self) -> None:
        """Close the device and cleanup resources. Override in subclasses if needed."""


@runtime_checkable
class ClosableDevice(Protocol):
    """Protocol for devices that can be checked if closed."""

    def is_closed(self) -> bool: ...


@runtime_checkable
class ScreenTrackingDevice(Protocol):
    """Protocol for devices that track screen IDs (like ESP32)."""

    def set_screen_id(self, screen_id: str) -> None: ...
