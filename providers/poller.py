"""A small background thread that repeats a step."""

import threading
from collections.abc import Callable

from logger import get_logger

logger = get_logger("Poller")

ERROR_DELAY = 5.0


class Poller:
    """
    Runs ``step`` on a daemon thread. ``step`` returns the delay in seconds before its next run.

    An exception in ``step`` is logged and the step runs again after ``ERROR_DELAY``, so a
    provider can never take the thread down.
    """

    def __init__(self, name: str, step: Callable[[], float]) -> None:
        """Create a stopped poller."""
        self._name = name
        self._step = step
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None

    def start(self) -> None:
        """Start the thread. Calling it twice has no effect."""
        if self._thread is not None:
            return
        self._thread = threading.Thread(target=self._run, name=f"poller-{self._name}", daemon=True)
        self._thread.start()

    def stop(self, timeout: float = 2.0) -> None:
        """Ask the thread to stop and wait briefly for it."""
        self._stop.set()
        if self._thread is not None:
            self._thread.join(timeout)

    def _run(self) -> None:
        """Thread body."""
        while not self._stop.is_set():
            try:
                delay = self._step()
            except Exception:
                logger.exception(f"{self._name} step failed")
                delay = ERROR_DELAY
            self._stop.wait(delay)
