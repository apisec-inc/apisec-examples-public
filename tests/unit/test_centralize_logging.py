#!/usr/bin/env python3
"""Test centralize_logging module (stdlib only)."""

from __future__ import annotations

import json
import logging
import sys
from io import StringIO
from pathlib import Path

# Add lib to path for standalone execution
LIB_DIR = Path(__file__).resolve().parents[2] / "lib"
if str(LIB_DIR) not in sys.path:
    sys.path.insert(0, str(LIB_DIR))

from centralize_logging import (
    JSONFormatter,
    StructuredFormatter,
    correlation_context,
    get_correlation_id,
    get_logger,
    get_test_logger,
    new_correlation_id,
    sanitize_token,
    setup_logging,
)


def test_sanitize_token() -> None:
    """Test token sanitization."""
    # Long token
    assert sanitize_token("1234567890abcdef") == "1234...cdef"

    # Short token (masked completely)
    assert sanitize_token("short") == "***"
    assert sanitize_token("") == "***"

    # Edge case: exactly 8 chars
    assert sanitize_token("12345678") == "***"

    # Edge case: 9 chars (just above threshold)
    assert sanitize_token("123456789") == "1234...6789"


def test_correlation_id_generation() -> None:
    """Test correlation ID generation."""
    corr_id = new_correlation_id()
    assert isinstance(corr_id, str)
    assert len(corr_id) > 0

    # Each call should produce unique IDs
    corr_id2 = new_correlation_id()
    assert corr_id != corr_id2


def test_correlation_context() -> None:
    """Test correlation context manager."""
    test_id = "test-correlation-123"

    with correlation_context(test_id):
        assert get_correlation_id() == test_id

    # After context exits, new ID should be generated
    new_id = get_correlation_id()
    assert new_id != test_id


def test_structured_formatter() -> None:
    """Test structured log formatter."""
    formatter = StructuredFormatter(datefmt="%Y-%m-%d %H:%M:%S")

    record = logging.LogRecord(
        name="test",
        level=logging.INFO,
        pathname="test.py",
        lineno=42,
        msg="test_event",
        args=(),
        exc_info=None,
    )

    # Add extra fields
    record.correlation_id = "req-123"
    record.app_id = "app-456"

    output = formatter.format(record)

    assert "INFO" in output
    assert "test_event" in output
    assert "correlation_id='req-123'" in output
    assert "app_id='app-456'" in output


def test_json_formatter() -> None:
    """Test JSON log formatter."""
    formatter = JSONFormatter()

    record = logging.LogRecord(
        name="test",
        level=logging.INFO,
        pathname="test.py",
        lineno=42,
        msg="test_event",
        args=(),
        exc_info=None,
    )

    # Add extra fields
    record.correlation_id = "req-123"
    record.app_id = "app-456"

    output = formatter.format(record)

    # Parse JSON to verify structure
    log_data = json.loads(output)

    assert log_data["level"] == "INFO"
    assert log_data["event"] == "test_event"
    assert log_data["correlation_id"] == "req-123"
    assert log_data["app_id"] == "app-456"
    assert "timestamp" in log_data


def test_setup_logging_text_format() -> None:
    """Test logging setup with text format."""
    stream = StringIO()

    setup_logging(level="INFO", log_format="text", stream=stream)

    logger = get_logger("test_script")
    logger.info("test_event", extra={"correlation_id": "req-123", "key": "value"})

    output = stream.getvalue()
    assert "test_event" in output
    assert "correlation_id='req-123'" in output
    assert "key='value'" in output


def test_setup_logging_json_format() -> None:
    """Test logging setup with JSON format."""
    stream = StringIO()

    setup_logging(level="INFO", log_format="json", stream=stream)

    logger = get_logger("test_script")
    logger.info("test_event", extra={"correlation_id": "req-123", "app_id": "app-456"})

    output = stream.getvalue()
    lines = [line for line in output.strip().split("\n") if line]

    # Parse each JSON log line
    for line in lines:
        log_data = json.loads(line)
        if log_data.get("event") == "test_event":
            assert log_data["correlation_id"] == "req-123"
            assert log_data["app_id"] == "app-456"
            break
    else:
        assert False, "test_event not found in logs"


def test_capturing_logger() -> None:
    """Test capturing logger for tests."""
    logger = get_test_logger()

    # Log various events
    logger.info("event1", extra={"key1": "value1", "correlation_id": "req-123"})
    logger.warning("event2", extra={"key2": "value2", "correlation_id": "req-123"})
    logger.error("event3", extra={"key3": "value3", "correlation_id": "req-123"}, exc_info=True)

    # Verify captured calls
    assert len(logger.calls) == 3

    assert logger.calls[0]["event"] == "event1"
    assert logger.calls[0]["level"] == "INFO"
    assert logger.calls[0]["key1"] == "value1"

    assert logger.calls[1]["event"] == "event2"
    assert logger.calls[1]["level"] == "WARNING"

    assert logger.calls[2]["event"] == "event3"
    assert logger.calls[2]["level"] == "ERROR"
    assert logger.calls[2]["exc_info"] is True


def test_logger_with_correlation_context() -> None:
    """Test logger with correlation context."""
    stream = StringIO()
    setup_logging(level="INFO", log_format="text", stream=stream)

    logger = get_logger("test_module")

    with correlation_context("req-abc-123") as corr_id:
        logger.info("operation_started", extra={"correlation_id": corr_id})
        logger.info("operation_completed", extra={"correlation_id": corr_id, "result": "success"})

    output = stream.getvalue()
    # Should have 2 logs with our correlation_id (setup_logging uses "system_init")
    assert output.count("correlation_id='req-abc-123'") == 2


def test_error_logging_with_exception() -> None:
    """Test error logging with exception info."""
    stream = StringIO()
    setup_logging(level="INFO", log_format="text", stream=stream)

    logger = get_logger("test_error")

    try:
        raise ValueError("test error message")
    except ValueError as e:
        logger.error(
            "operation_failed",
            extra={
                "correlation_id": "req-error-123",
                "error_type": type(e).__name__,
                "error_message": str(e),
            },
            exc_info=True,
        )

    output = stream.getvalue()
    assert "operation_failed" in output
    assert "correlation_id='req-error-123'" in output
    assert "error_type='ValueError'" in output
    assert "error_message='test error message'" in output
    assert "Traceback" in output


def test_multiple_loggers() -> None:
    """Test multiple loggers with different names."""
    stream = StringIO()
    setup_logging(level="DEBUG", log_format="text", stream=stream)

    logger1 = get_logger("module1")
    logger2 = get_logger("module2")

    logger1.info("event_from_module1", extra={"correlation_id": "req-123"})
    logger2.info("event_from_module2", extra={"correlation_id": "req-123"})

    output = stream.getvalue()
    assert "module1" in output
    assert "module2" in output
    assert "event_from_module1" in output
    assert "event_from_module2" in output


if __name__ == "__main__":
    print("Running centralize_logging tests...")

    test_sanitize_token()
    print("✓ test_sanitize_token")

    test_correlation_id_generation()
    print("✓ test_correlation_id_generation")

    test_correlation_context()
    print("✓ test_correlation_context")

    test_structured_formatter()
    print("✓ test_structured_formatter")

    test_json_formatter()
    print("✓ test_json_formatter")

    test_setup_logging_text_format()
    print("✓ test_setup_logging_text_format")

    test_setup_logging_json_format()
    print("✓ test_setup_logging_json_format")

    test_capturing_logger()
    print("✓ test_capturing_logger")

    test_logger_with_correlation_context()
    print("✓ test_logger_with_correlation_context")

    test_error_logging_with_exception()
    print("✓ test_error_logging_with_exception")

    test_multiple_loggers()
    print("✓ test_multiple_loggers")

    print("\nAll tests passed! ✨")

