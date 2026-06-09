#!/usr/bin/env python3
"""Advanced regression tests for centralize_logging module.

These tests focus on:
1. Edge cases and boundary conditions
2. Integration scenarios (how functions work together)
3. Common failure modes
4. Invariants that must ALWAYS hold
5. Real-world usage patterns

Why: Catch regressions that basic unit tests might miss.
"""

from __future__ import annotations

import logging
import os
import sys
import threading
from io import StringIO
from pathlib import Path

# Add lib to path
LIB_DIR = Path(__file__).resolve().parents[2] / "lib"
if str(LIB_DIR) not in sys.path:
    sys.path.insert(0, str(LIB_DIR))

from centralize_logging import (
    correlation_context,
    get_correlation_id,
    get_logger,
    new_correlation_id,
    sanitize_token,
    setup_logging,
)

# ============================================================================
# EDGE CASES & BOUNDARY CONDITIONS
# ============================================================================


def test_sanitize_token_edge_cases() -> None:
    """Test token sanitization with edge cases."""
    # Empty string
    assert sanitize_token("") == "***"

    # None-like (should be handled by caller, but test robustness)
    # Note: Current implementation expects string, this documents the contract

    # Single character
    assert sanitize_token("a") == "***"

    # Exactly at threshold (8 chars)
    assert sanitize_token("12345678") == "***"

    # One over threshold (9 chars)
    result = sanitize_token("123456789")
    assert result.startswith("1234")
    assert result.endswith("6789")
    assert "..." in result

    # Very long tokens (shouldn't cause performance issues)
    long_token = "x" * 10000
    result = sanitize_token(long_token)
    assert len(result) < 20  # Should be "xxxx...xxxx"
    assert result == "xxxx...xxxx"

    # Tokens with special characters
    assert sanitize_token("Bearer abc123!@#$%") == "Bear...@#$%"

    # Unicode tokens
    unicode_token = "🔒secret🔒token🔒"
    result = sanitize_token(unicode_token)
    assert len(result) <= len(unicode_token)  # Sanitized version shouldn't be longer


def test_correlation_id_uniqueness() -> None:
    """Test that correlation IDs are truly unique."""
    # Generate many IDs and ensure no collisions
    ids = {new_correlation_id() for _ in range(1000)}
    assert len(ids) == 1000  # All unique

    # IDs should be valid UUIDs (36 chars with dashes)
    for corr_id in list(ids)[:10]:
        assert len(corr_id) == 36
        assert corr_id.count("-") == 4


def test_logger_with_invalid_log_levels() -> None:
    """Test setup_logging handles invalid log levels gracefully."""
    stream = StringIO()

    # Invalid string level - should default to WARNING
    setup_logging(level="INVALID", log_format="text", stream=stream)
    logger = get_logger("test")
    logger.warning("test_warning", extra={"correlation_id": "test-123"})
    logger.debug("test_debug", extra={"correlation_id": "test-123"})  # Should not appear

    output = stream.getvalue()
    assert "test_warning" in output
    assert "test_debug" not in output  # DEBUG below WARNING threshold


def test_extra_fields_with_special_characters() -> None:
    """Test that extra fields with special characters are handled safely."""
    stream = StringIO()
    setup_logging(level="INFO", log_format="json", stream=stream)

    logger = get_logger("test")
    logger.info(
        "test_event",
        extra={
            "correlation_id": "test-123",
            "special_chars": "quotes\"and'newlines\nand\ttabs",
            "unicode": "emoji 🎉 and symbols ∑∫∂",
            "nested_quote": 'value with "quotes" inside',
        },
    )

    output = stream.getvalue()
    # Should produce valid JSON despite special characters
    import json

    for line in output.strip().split("\n"):
        if line:
            log_data = json.loads(line)  # Should not raise
            if log_data.get("event") == "test_event":
                assert log_data["correlation_id"] == "test-123"
                assert "emoji" in log_data["unicode"]


# ============================================================================
# INTEGRATION SCENARIOS (REAL-WORLD PATTERNS)
# ============================================================================


def test_nested_correlation_contexts() -> None:
    """Test nested correlation contexts (should use innermost)."""
    outer_id = "outer-123"
    inner_id = "inner-456"

    with correlation_context(outer_id):
        assert get_correlation_id() == outer_id

        with correlation_context(inner_id):
            assert get_correlation_id() == inner_id

        # After inner context exits, should return to outer
        assert get_correlation_id() == outer_id


def test_correlation_id_across_function_calls() -> None:
    """Test correlation ID propagates correctly through function calls."""
    results = []

    def inner_function() -> None:
        results.append(get_correlation_id())

    def middle_function() -> None:
        inner_function()
        results.append(get_correlation_id())

    test_id = "propagation-test-789"
    with correlation_context(test_id):
        middle_function()
        results.append(get_correlation_id())

    # All should have seen the same correlation ID
    assert len(results) == 3
    assert all(r == test_id for r in results)


def test_logging_with_exceptions_preserves_context() -> None:
    """Test that logging exceptions doesn't lose correlation context."""
    stream = StringIO()
    setup_logging(level="INFO", log_format="text", stream=stream)

    logger = get_logger("test_exception")
    test_id = "exception-test-999"

    with correlation_context(test_id):
        try:
            raise ValueError("Test exception")
        except ValueError as e:
            logger.error(
                "error_occurred",
                extra={
                    "correlation_id": get_correlation_id(),
                    "error_type": type(e).__name__,
                },
                exc_info=True,
            )

    output = stream.getvalue()
    assert f"correlation_id='{test_id}'" in output
    assert "ValueError" in output
    assert "Traceback" in output


def test_multiple_scripts_with_different_correlation_ids() -> None:
    """Test that different 'scripts' can have different correlation IDs."""
    stream = StringIO()
    setup_logging(level="INFO", log_format="json", stream=stream)

    # Simulate script1
    script1_id = "script1-aaa"
    logger1 = get_logger("script1")
    with correlation_context(script1_id):
        logger1.info("script1_event", extra={"correlation_id": get_correlation_id()})

    # Simulate script2 (different correlation ID)
    script2_id = "script2-bbb"
    logger2 = get_logger("script2")
    with correlation_context(script2_id):
        logger2.info("script2_event", extra={"correlation_id": get_correlation_id()})

    output = stream.getvalue()
    import json

    logs = [json.loads(line) for line in output.strip().split("\n") if line]

    # Find our events
    script1_logs = [log for log in logs if log.get("event") == "script1_event"]
    script2_logs = [log for log in logs if log.get("event") == "script2_event"]

    assert len(script1_logs) == 1
    assert len(script2_logs) == 1
    assert script1_logs[0]["correlation_id"] == script1_id
    assert script2_logs[0]["correlation_id"] == script2_id


# ============================================================================
# INVARIANTS (PROPERTIES THAT MUST ALWAYS HOLD)
# ============================================================================


def test_invariant_sanitized_tokens_never_exceed_original_length() -> None:
    """Invariant: Sanitized tokens should never be longer than originals."""
    test_tokens = [
        "",
        "a",
        "short",
        "exactly8",
        "little-longer-token",
        "Bearer " + ("x" * 100),
        "🔒" * 50,
    ]

    for token in test_tokens:
        sanitized = sanitize_token(token)
        # Sanitized should be same or shorter (never longer)
        assert len(sanitized) <= max(len(token), 3)  # "***" is minimum


def test_invariant_correlation_ids_persist_within_context() -> None:
    """Invariant: Correlation ID must not change within a context."""
    test_id = "invariant-test-123"

    with correlation_context(test_id):
        # Call get_correlation_id many times
        ids = [get_correlation_id() for _ in range(100)]

        # All must be identical
        assert len(set(ids)) == 1
        assert ids[0] == test_id


def test_invariant_json_logs_are_always_parseable() -> None:
    """Invariant: JSON format must ALWAYS produce parseable JSON."""
    stream = StringIO()
    setup_logging(level="DEBUG", log_format="json", stream=stream)

    logger = get_logger("invariant_test")

    # Try various edge cases that might break JSON
    test_cases: list[dict[str, object]] = [
        {"correlation_id": "test-1", "value": 'quotes"inside'},
        {"correlation_id": "test-2", "value": "newline\ninside"},
        {"correlation_id": "test-3", "value": "tab\tinside"},
        {"correlation_id": "test-4", "value": "backslash\\inside"},
        {"correlation_id": "test-5", "value": None},
        {"correlation_id": "test-6", "numeric": 12345},
        {"correlation_id": "test-7", "float": 123.456},
        {"correlation_id": "test-8", "bool": True},
    ]

    for extra in test_cases:
        logger.info(f"test_event_{extra['correlation_id']}", extra=extra)

    output = stream.getvalue()
    import json

    # Every line must be valid JSON
    lines = [line for line in output.strip().split("\n") if line]
    for line in lines:
        try:
            json.loads(line)  # Should not raise
        except json.JSONDecodeError as e:
            assert False, f"Invalid JSON: {line}\nError: {e}"


def test_invariant_log_setup_is_idempotent() -> None:
    """Invariant: Calling setup_logging multiple times should be safe."""
    stream = StringIO()

    # Call setup multiple times
    setup_logging(level="INFO", log_format="text", stream=stream)
    setup_logging(level="DEBUG", log_format="text", stream=stream)
    setup_logging(level="INFO", log_format="text", stream=stream)

    # Should still work correctly
    logger = get_logger("idempotent_test")
    logger.info("test_event", extra={"correlation_id": "test-123"})

    output = stream.getvalue()
    assert "test_event" in output

    # Should not have duplicate handlers (would cause duplicate logs)
    event_count = output.count("test_event")
    assert event_count == 1  # Only logged once despite multiple setups


# ============================================================================
# THREAD SAFETY (CORRELATION IDS)
# ============================================================================


def test_correlation_ids_are_thread_safe() -> None:
    """Test that correlation IDs work correctly across threads."""
    results = {}

    def worker(worker_id: int) -> None:
        """Each thread gets its own correlation ID."""
        corr_id = f"thread-{worker_id}"
        with correlation_context(corr_id):
            # Simulate some work
            import time

            time.sleep(0.01)
            # Get correlation ID - should match what we set
            results[worker_id] = get_correlation_id()

    threads = []
    for i in range(10):
        t = threading.Thread(target=worker, args=(i,))
        threads.append(t)
        t.start()

    for t in threads:
        t.join()

    # Each thread should have its own correlation ID
    for i in range(10):
        assert results[i] == f"thread-{i}"


# ============================================================================
# COMMON FAILURE MODES
# ============================================================================


def test_logging_before_setup_still_works() -> None:
    """Test that logging before setup_logging() doesn't crash."""
    # Reset logging (simulate fresh start)
    logging.root.handlers = []

    # Log before setup
    logger = get_logger("before_setup")
    logger.info("early_log", extra={"correlation_id": "test-123"})

    # Should not crash (may not appear, but shouldn't error)
    # Now setup and log again
    stream = StringIO()
    setup_logging(level="INFO", log_format="text", stream=stream)
    logger.info("after_setup", extra={"correlation_id": "test-456"})

    output = stream.getvalue()
    assert "after_setup" in output


def test_missing_correlation_id_doesnt_crash() -> None:
    """Test that omitting correlation_id doesn't crash (just logs without it)."""
    stream = StringIO()
    setup_logging(level="INFO", log_format="text", stream=stream)

    logger = get_logger("missing_corr_id")

    # Log without correlation_id (should still work)
    logger.info("event_without_correlation_id", extra={"other_field": "value"})

    output = stream.getvalue()
    assert "event_without_correlation_id" in output
    assert "other_field='value'" in output


def test_logger_with_non_string_extra_values() -> None:
    """Test that extra fields with non-string values work correctly."""
    stream = StringIO()
    setup_logging(level="INFO", log_format="text", stream=stream)

    logger = get_logger("test_types")

    # Various Python types
    logger.info(
        "mixed_types",
        extra={
            "correlation_id": "test-123",
            "int_value": 42,
            "float_value": 3.14,
            "bool_value": True,
            "none_value": None,
            "list_value": [1, 2, 3],
            "dict_value": {"nested": "value"},
        },
    )

    output = stream.getvalue()
    assert "mixed_types" in output
    assert "int_value=42" in output
    assert "float_value=3.14" in output


# ============================================================================
# ENVIRONMENT VARIABLE HANDLING
# ============================================================================


def test_log_level_from_environment() -> None:
    """Test that LOG_LEVEL environment variable is respected."""
    # Save original
    original_level = os.environ.get("LOG_LEVEL")

    try:
        os.environ["LOG_LEVEL"] = "ERROR"
        stream = StringIO()
        setup_logging(stream=stream)  # Should read from env

        logger = get_logger("env_test")
        logger.info("info_message", extra={"correlation_id": "test-123"})
        logger.error("error_message", extra={"correlation_id": "test-123"})

        output = stream.getvalue()
        # INFO should be filtered out (level is ERROR)
        assert "info_message" not in output
        assert "error_message" in output

    finally:
        # Restore original
        if original_level is not None:
            os.environ["LOG_LEVEL"] = original_level
        elif "LOG_LEVEL" in os.environ:
            del os.environ["LOG_LEVEL"]


def test_log_format_from_environment() -> None:
    """Test that LOG_FORMAT environment variable is respected."""
    original_format = os.environ.get("LOG_FORMAT")

    try:
        os.environ["LOG_FORMAT"] = "json"
        stream = StringIO()
        setup_logging(level="INFO", stream=stream)  # Should read format from env

        logger = get_logger("format_test")
        logger.info("test_event", extra={"correlation_id": "test-123"})

        output = stream.getvalue()
        # Should be JSON
        import json

        logs = [json.loads(line) for line in output.strip().split("\n") if line]
        assert any(log.get("event") == "test_event" for log in logs)

    finally:
        if original_format is not None:
            os.environ["LOG_FORMAT"] = original_format
        elif "LOG_FORMAT" in os.environ:
            del os.environ["LOG_FORMAT"]


# ============================================================================
# RUN ALL TESTS
# ============================================================================

if __name__ == "__main__":
    print("Running advanced regression tests...\n")

    tests = [
        # Edge cases
        ("Edge: Token sanitization", test_sanitize_token_edge_cases),
        ("Edge: Correlation ID uniqueness", test_correlation_id_uniqueness),
        ("Edge: Invalid log levels", test_logger_with_invalid_log_levels),
        ("Edge: Special characters in extra fields", test_extra_fields_with_special_characters),
        # Integration
        ("Integration: Nested contexts", test_nested_correlation_contexts),
        ("Integration: Cross-function propagation", test_correlation_id_across_function_calls),
        ("Integration: Exceptions preserve context", test_logging_with_exceptions_preserves_context),
        ("Integration: Multiple scripts", test_multiple_scripts_with_different_correlation_ids),
        # Invariants
        ("Invariant: Sanitized length", test_invariant_sanitized_tokens_never_exceed_original_length),
        (
            "Invariant: Correlation ID persistence",
            test_invariant_correlation_ids_persist_within_context,
        ),
        ("Invariant: JSON parseability", test_invariant_json_logs_are_always_parseable),
        ("Invariant: Setup idempotence", test_invariant_log_setup_is_idempotent),
        # Thread safety
        ("Thread safety: Correlation IDs", test_correlation_ids_are_thread_safe),
        # Failure modes
        ("Failure mode: Logging before setup", test_logging_before_setup_still_works),
        ("Failure mode: Missing correlation_id", test_missing_correlation_id_doesnt_crash),
        ("Failure mode: Non-string values", test_logger_with_non_string_extra_values),
        # Environment
        ("Environment: LOG_LEVEL", test_log_level_from_environment),
        ("Environment: LOG_FORMAT", test_log_format_from_environment),
    ]

    passed = 0
    failed = 0

    for name, test_func in tests:
        try:
            test_func()
            print(f"✓ {name}")
            passed += 1
        except AssertionError as e:
            print(f"✗ {name}: {e}")
            failed += 1
        except Exception as e:
            print(f"✗ {name}: Unexpected error: {e}")
            failed += 1

    print(f"\n{'='*60}")
    print(f"Results: {passed} passed, {failed} failed")
    print(f"{'='*60}")

    if failed > 0:
        sys.exit(1)
    else:
        print("\n✨ All advanced tests passed!")

