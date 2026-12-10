"""
Centralized logging for the LCD Stats application.

Every module logs through a child of the ``lcdstats`` logger. Nothing is
configured until ``AppLogger.setup`` runs, so the level chosen on the command
line always wins, whatever the import order.
"""

import logging
import logging.handlers
import os
import sys
from pathlib import Path
from typing import TextIO

ROOT_LOGGER_NAME = "lcdstats"
CONSOLE_FORMAT = "%(asctime)s [%(levelname)s] [%(name)s] %(message)s"
DATE_FORMAT = "%H:%M:%S"
FILE_MAX_BYTES = 1_000_000
FILE_BACKUP_COUNT = 3


class ColoredFormatter(logging.Formatter):
    """Formatter that colours the level name with ANSI codes."""

    COLORS = {
        "DEBUG": "\033[36m",
        "INFO": "\033[32m",
        "WARNING": "\033[33m",
        "ERROR": "\033[31m",
        "CRITICAL": "\033[35m",
    }
    RESET = "\033[0m"

    def format(self, record: logging.LogRecord) -> str:
        """Format the record with a coloured level name."""
        levelname = record.levelname
        color = self.COLORS.get(levelname)
        if color:
            record.levelname = f"{color}{levelname}{self.RESET}"
        try:
            return super().format(record)
        finally:
            record.levelname = levelname


def _supports_color(stream: TextIO) -> bool:
    """Return True when the stream is an interactive terminal and colour is not disabled."""
    if os.environ.get("NO_COLOR"):
        return False
    isatty = getattr(stream, "isatty", None)
    return bool(isatty and isatty())


class AppLogger(object):
    """Configures the application logging tree."""

    _handlers: list[logging.Handler] = []

    @classmethod
    def setup(
        cls, level: int = logging.INFO, log_file: str | None = None, stream: TextIO | None = None
    ) -> None:
        """
        Configure logging. Safe to call again: the previous handlers are replaced.

        Args:
            level: Logging level for the whole application.
            log_file: Optional path of a rotating log file.
            stream: Console stream, defaults to stdout.
        """
        root = logging.getLogger(ROOT_LOGGER_NAME)
        for handler in cls._handlers:
            root.removeHandler(handler)
            handler.close()
        cls._handlers = []

        stream = stream if stream is not None else sys.stdout
        console = logging.StreamHandler(stream)
        if _supports_color(stream):
            console.setFormatter(ColoredFormatter(CONSOLE_FORMAT, datefmt=DATE_FORMAT))
        else:
            console.setFormatter(logging.Formatter(CONSOLE_FORMAT, datefmt=DATE_FORMAT))
        cls._handlers.append(console)

        if log_file:
            path = Path(log_file)
            path.parent.mkdir(parents=True, exist_ok=True)
            file_handler = logging.handlers.RotatingFileHandler(
                path, maxBytes=FILE_MAX_BYTES, backupCount=FILE_BACKUP_COUNT, encoding="utf-8"
            )
            file_handler.setFormatter(logging.Formatter("%(asctime)s [%(levelname)s] [%(name)s] %(message)s"))
            cls._handlers.append(file_handler)

        for handler in cls._handlers:
            root.addHandler(handler)
        root.setLevel(level)
        root.propagate = False

    @classmethod
    def set_level(cls, level: int) -> None:
        """Change the level of the whole application."""
        logging.getLogger(ROOT_LOGGER_NAME).setLevel(level)


def get_logger(module_name: str) -> logging.Logger:
    """
    Get a logger for the specified module.

    Usage:
        from logger import get_logger
        logger = get_logger('DataGatherer')
    """
    return logging.getLogger(f"{ROOT_LOGGER_NAME}.{module_name}")
