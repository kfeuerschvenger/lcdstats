"""Logging configuration tests."""

import io
import logging

import pytest

from logger import ROOT_LOGGER_NAME, AppLogger, get_logger


@pytest.fixture(autouse=True)
def _restore_logging():
    yield
    root = logging.getLogger(ROOT_LOGGER_NAME)
    for handler in list(AppLogger._handlers):
        root.removeHandler(handler)
        handler.close()
    AppLogger._handlers = []
    root.setLevel(logging.NOTSET)
    root.propagate = True


def test_debug_level_applies_to_loggers_created_before_setup():
    early = get_logger("Early")
    stream = io.StringIO()
    AppLogger.setup(level=logging.DEBUG, stream=stream)
    early.debug("visible")
    assert "visible" in stream.getvalue()


def test_default_info_level_hides_debug():
    stream = io.StringIO()
    AppLogger.setup(level=logging.INFO, stream=stream)
    log = get_logger("Quiet")
    log.debug("hidden")
    log.info("shown")
    output = stream.getvalue()
    assert "hidden" not in output
    assert "shown" in output


def test_setup_twice_does_not_duplicate_output():
    stream = io.StringIO()
    AppLogger.setup(level=logging.INFO, stream=stream)
    AppLogger.setup(level=logging.INFO, stream=stream)
    get_logger("Once").info("single")
    assert stream.getvalue().count("single") == 1


def test_output_has_timestamp_and_no_ansi_when_not_a_tty():
    stream = io.StringIO()
    AppLogger.setup(level=logging.INFO, stream=stream)
    get_logger("Plain").info("message")
    line = stream.getvalue().strip()
    assert "\033[" not in line
    assert line.endswith("[INFO] [lcdstats.Plain] message")
    assert line[2] == ":"
    assert line[5] == ":"


def test_log_file_is_written(tmp_path):
    path = tmp_path / "logs" / "app.log"
    AppLogger.setup(level=logging.INFO, log_file=str(path), stream=io.StringIO())
    get_logger("File").info("to disk")
    for handler in AppLogger._handlers:
        handler.flush()
    assert "to disk" in path.read_text(encoding="utf-8")
