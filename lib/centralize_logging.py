"""Logging configuration for standalone scripts (stdlib only).

This module provides structured logging capabilities using only Python's
standard library. No external dependencies required.

Why: Standalone scripts need consistent, structured logging without requiring
package installation. This provides correlation IDs, JSON output, and security
features using only stdlib.
"""

from __future__ import annotations

import json
import logging
import os
import sys
import uuid
from collections.abc import Generator
from contextlib import contextmanager
from contextvars import ContextVar
from datetime import UTC, datetime
from typing import Any

# Context variable for correlation ID propagation
correlation_id_var: ContextVar[str | None] = ContextVar("correlation_id", default=None)

# Minimum length for showing partial sensitive data
MIN_LENGTH_FOR_PARTIAL_DISPLAY = 8


class StructuredFormatter(logging.Formatter):
    """Format log records with structured fields in human-readable format."""

    def format(self, record: logging.LogRecord) -> str:
        """Format a log record with structured extra fields.

        Args:
            record: The log record to format

        Returns:
            Formatted log string with structured fields
        """
        # Base message format
        timestamp = self.formatTime(record, self.datefmt)
        base = f"{timestamp} [{record.levelname}] {record.name}: {record.getMessage()}"

        # Collect extra fields (exclude standard logging attributes)
        standard_attrs = {
            "name",
            "msg",
            "args",
            "created",
            "filename",
            "funcName",
            "levelname",
            "levelno",
            "lineno",
            "module",
            "msecs",
            "pathname",
            "process",
            "processName",
            "relativeCreated",
            "thread",
            "threadName",
            "exc_info",
            "exc_text",
            "stack_info",
            "getMessage",
            "message",
        }

        extra_fields = []
        for key, value in record.__dict__.items():
            if key not in standard_attrs:
                extra_fields.append(f"{key}={value!r}")

        # Add extra fields if present
        if extra_fields:
            base += " | " + " ".join(extra_fields)

        # Add exception info if present
        if record.exc_info:
            base += "\n" + self.formatException(record.exc_info)

        return base


class JSONFormatter(logging.Formatter):
    """Format log records as JSON for machine parsing."""

    def format(self, record: logging.LogRecord) -> str:
        """Format a log record as JSON.

        Args:
            record: The log record to format

        Returns:
            JSON string representation of the log record
        """
        log_data: dict[str, Any] = {
            "timestamp": datetime.now(UTC).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "event": record.getMessage(),
            "module": record.module,
            "line": record.lineno,
        }

        # Include extra fields if present
        standard_attrs = {
            "name",
            "msg",
            "args",
            "created",
            "filename",
            "funcName",
            "levelname",
            "levelno",
            "lineno",
            "module",
            "msecs",
            "pathname",
            "process",
            "processName",
            "relativeCreated",
            "thread",
            "threadName",
            "exc_info",
            "exc_text",
            "stack_info",
            "getMessage",
            "message",
        }

        for key, value in record.__dict__.items():
            if key not in standard_attrs:
                log_data[key] = value

        # Include exception info if present
        if record.exc_info:
            log_data["exception"] = self.formatException(record.exc_info)

        return json.dumps(log_data, default=str)


def setup_logging(
    level: str | int | None = None, log_format: str | None = None, stream: Any = None
) -> None:
    """Configure logging for standalone scripts.

    Args:
        level: Log level as string (DEBUG, INFO, WARNING, ERROR, CRITICAL) or int.
               If None, checks LOG_LEVEL environment variable, defaults to WARNING.
        log_format: Output format: "json" or "text". If None, checks LOG_FORMAT
                   environment variable, defaults to "text".
        stream: Output stream (default: sys.stderr)

    Environment:
        LOG_LEVEL: DEBUG, INFO, WARNING, ERROR, CRITICAL (default: WARNING)
        LOG_FORMAT: json or text (default: text)

    Example:
        >>> setup_logging()  # Use env vars
        >>> setup_logging(level="DEBUG", log_format="json")
    """
    # Determine log level
    if level is None:
        level = os.getenv("LOG_LEVEL", "WARNING")

    if isinstance(level, int):
        log_level_num = level
        level_name = {
            10: "DEBUG",
            20: "INFO",
            30: "WARNING",
            40: "ERROR",
            50: "CRITICAL",
        }.get(level, "WARNING")
    else:
        level_name = str(level).upper()
        log_level_num = {
            "DEBUG": logging.DEBUG,
            "INFO": logging.INFO,
            "WARNING": logging.WARNING,
            "ERROR": logging.ERROR,
            "CRITICAL": logging.CRITICAL,
        }.get(level_name, logging.WARNING)

    # Determine format
    if log_format is None:
        log_format = os.getenv("LOG_FORMAT", "text").lower()

    # Configure root logger
    root_logger = logging.getLogger()
    root_logger.setLevel(log_level_num)

    # Remove existing handlers to avoid duplicates
    for handler in root_logger.handlers[:]:
        root_logger.removeHandler(handler)

    # Create handler with appropriate formatter
    handler = logging.StreamHandler(stream or sys.stderr)
    handler.setLevel(log_level_num)

    if log_format == "json":
        handler.setFormatter(JSONFormatter())
    else:
        formatter = StructuredFormatter(fmt="%(message)s", datefmt="%Y-%m-%d %H:%M:%S")
        handler.setFormatter(formatter)

    root_logger.addHandler(handler)

    # Log configuration
    logger = logging.getLogger(__name__)
    logger.info(
        "logging_configured",
        extra={"level": level_name, "format": log_format, "correlation_id": "system_init"},
    )


def get_logger(name: str) -> logging.Logger:
    """Get a logger for the given name.

    Args:
        name: Logger name (typically __name__)

    Returns:
        Logger instance

    Example:
        >>> logger = get_logger(__name__)
        >>> logger.info("event", extra={"key": "value"})
    """
    return logging.getLogger(name)


def new_correlation_id() -> str:
    """Generate a new correlation ID.

    Returns:
        A new UUID-based correlation ID

    Example:
        >>> correlation_id = new_correlation_id()
        >>> correlation_id  # doctest: +SKIP
        '550e8400-e29b-41d4-a716-446655440000'
    """
    return str(uuid.uuid4())


def get_correlation_id() -> str:
    """Get current correlation ID or create a new one.

    Returns:
        The correlation ID for the current context

    Example:
        >>> with correlation_context("test-123"):
        ...     assert get_correlation_id() == "test-123"
    """
    correlation_id = correlation_id_var.get()
    if correlation_id is None:
        correlation_id = new_correlation_id()
        correlation_id_var.set(correlation_id)
    return correlation_id


@contextmanager
def correlation_context(correlation_id: str) -> Generator[str, None, None]:
    """Set correlation ID for all operations in this context.

    Args:
        correlation_id: The correlation ID to use

    Yields:
        The correlation ID

    Example:
        >>> logger = get_logger(__name__)
        >>> with correlation_context("req-123") as req_id:
        ...     logger.info("started", extra={"correlation_id": req_id})
    """
    token = correlation_id_var.set(correlation_id)
    try:
        yield correlation_id
    finally:
        correlation_id_var.reset(token)


def sanitize_token(token: str) -> str:
    """Sanitize sensitive tokens for safe logging.

    Shows only first and last 4 characters for tokens longer than 8 chars.
    Shorter tokens are completely masked.

    Args:
        token: The sensitive token to sanitize

    Returns:
        Sanitized version showing only first/last 4 chars or "***"

    Examples:
        >>> sanitize_token("1234567890abcdef")
        '1234...cdef'
        >>> sanitize_token("short")
        '***'
        >>> sanitize_token("")
        '***'
    """
    if not token or len(token) <= MIN_LENGTH_FOR_PARTIAL_DISPLAY:
        return "***"
    return f"{token[:4]}...{token[-4:]}"


def sanitize_sensitive_data(data: str) -> str:
    """Sanitize sensitive data before logging.

    Alias for sanitize_token for backward compatibility.

    Args:
        data: The sensitive string to sanitize

    Returns:
        A sanitized version of the string

    Examples:
        >>> sanitize_sensitive_data("Bearer abc123xyz789")
        'Bear...x789'
    """
    return sanitize_token(data)


def get_debug_mode() -> bool:
    """Check if debug mode is enabled via environment variables.

    Returns:
        True if APISEC_DEBUG or DEBUG is set to truthy value

    Example:
        >>> os.environ["APISEC_DEBUG"] = "1"
        >>> get_debug_mode()
        True
    """
    debug_vars = ["APISEC_DEBUG", "DEBUG"]
    for var in debug_vars:
        value = os.getenv(var, "").lower()
        if value in ("true", "1", "yes", "on"):
            return True
    return False


def log_script_start(script_name: str, correlation_id: str, args: list[str] | None = None) -> None:
    """Log script startup with standard fields.

    Args:
        script_name: Name of the script
        correlation_id: Correlation ID for this execution
        args: Command-line arguments (optional)

    Example:
        >>> log_script_start("register_app", "req-123", ["--app-name", "test"])
    """
    logger = logging.getLogger(script_name)
    extra: dict[str, Any] = {"script": script_name, "correlation_id": correlation_id}
    if args:
        extra["script_args"] = args
    logger.info("script_started", extra=extra)


def log_script_complete(script_name: str, correlation_id: str, result: Any = None) -> None:
    """Log script completion with standard fields.

    Args:
        script_name: Name of the script
        correlation_id: Correlation ID for this execution
        result: Result data (optional)

    Example:
        >>> log_script_complete("register_app", "req-123", {"app_id": "abc"})
    """
    logger = logging.getLogger(script_name)
    extra: dict[str, Any] = {"script": script_name, "correlation_id": correlation_id}
    if result is not None:
        extra["result"] = result
    logger.info("script_completed", extra=extra)


def log_script_error(
    script_name: str, correlation_id: str, error: Exception, exc_info: bool = True
) -> None:
    """Log script error with standard fields.

    Args:
        script_name: Name of the script
        correlation_id: Correlation ID for this execution
        error: The exception that occurred
        exc_info: Whether to include exception traceback

    Example:
        >>> try:
        ...     raise ValueError("test error")
        ... except ValueError as e:
        ...     log_script_error("my_script", "req-123", e)
    """
    logger = logging.getLogger(script_name)
    logger.error(
        "script_failed",
        extra={
            "script": script_name,
            "correlation_id": correlation_id,
            "error_type": type(error).__name__,
            "error_message": str(error),
        },
        exc_info=exc_info,
    )


# Backward compatibility aliases
def setup_api_request_logging(debug_mode: bool | None = None) -> None:
    """Setup API request logging (backward compatibility).

    Args:
        debug_mode: If True, sets DEBUG level. If None, checks APISEC_DEBUG env var.

    Example:
        >>> setup_api_request_logging(debug_mode=True)
    """
    if debug_mode is None:
        debug_mode = get_debug_mode()

    level = "DEBUG" if debug_mode else "INFO"
    setup_logging(level=level)


def get_or_create_correlation_id() -> str:
    """Get current correlation ID or create new one (backward compatibility).

    Returns:
        The correlation ID for the current context

    Example:
        >>> corr_id = get_or_create_correlation_id()
        >>> isinstance(corr_id, str)
        True
    """
    return get_correlation_id()


# Test utilities
class CapturingLogger:
    """Logger that captures calls for testing purposes.

    Example:
        >>> logger = CapturingLogger()
        >>> logger.info("test_event", extra={"value": 42})
        >>> len(logger.calls)
        1
        >>> logger.calls[0]["event"]
        'test_event'
    """

    def __init__(self) -> None:
        """Initialize the capturing logger."""
        self.calls: list[dict[str, Any]] = []

    def _capture(self, level: str, event: str, extra: dict[str, Any] | None = None) -> None:
        """Capture a log call.

        Args:
            level: Log level name
            event: Event name
            extra: Extra fields
        """
        call_data = {"level": level, "event": event}
        if extra:
            call_data.update(extra)
        self.calls.append(call_data)

    def debug(self, event: str, extra: dict[str, Any] | None = None) -> None:
        """Capture DEBUG log."""
        self._capture("DEBUG", event, extra)

    def info(self, event: str, extra: dict[str, Any] | None = None) -> None:
        """Capture INFO log."""
        self._capture("INFO", event, extra)

    def warning(self, event: str, extra: dict[str, Any] | None = None) -> None:
        """Capture WARNING log."""
        self._capture("WARNING", event, extra)

    def error(
        self, event: str, extra: dict[str, Any] | None = None, exc_info: bool = False
    ) -> None:
        """Capture ERROR log."""
        call_data = extra or {}
        if exc_info:
            call_data["exc_info"] = True
        self._capture("ERROR", event, call_data)

    def critical(self, event: str, extra: dict[str, Any] | None = None) -> None:
        """Capture CRITICAL log."""
        self._capture("CRITICAL", event, extra)


def get_test_logger() -> CapturingLogger:
    """Get a logger for unit testing that captures log output.

    Returns:
        A CapturingLogger instance for testing

    Example:
        >>> logger = get_test_logger()
        >>> logger.info("test_event", extra={"value": 42})
        >>> assert logger.calls[0]["event"] == "test_event"
        >>> assert logger.calls[0]["value"] == 42
    """
    return CapturingLogger()
