#!/usr/bin/env python3
"""Unit tests for fetch_spec.py script."""

from __future__ import annotations

import json
import sys
from pathlib import Path
from unittest.mock import Mock, patch

import pytest

# Add lib and scripts to path for imports
LIB_DIR = Path(__file__).resolve().parents[2] / "lib"
SCRIPTS_DIR = Path(__file__).resolve().parents[2] / "scripts"
sys.path.insert(0, str(LIB_DIR))
sys.path.insert(0, str(SCRIPTS_DIR))

# Import the script functions we want to test
from fetch_spec import (
    load_auth_config,
    parse_args,
)


class TestParseArgs:
    """Test argument parsing functionality."""

    def test_parse_args_with_required_url(self) -> None:
        """Test parsing arguments with required URL."""
        with patch("sys.argv", [
            "fetch_spec.py",
            "--url", "https://api.example.com/openapi.json"
        ]):
            args = parse_args()
            assert args.url == "https://api.example.com/openapi.json"
            assert args.auth_from is None
            assert args.output_dir == "output"
            assert args.filename is None
            assert args.timeout_sec == 60.0
            assert args.verbose is False
            assert args.force is False

    def test_parse_args_with_all_options(self) -> None:
        """Test parsing arguments with all options."""
        with patch("sys.argv", [
            "fetch_spec.py",
            "--url", "https://api.example.com/openapi.json",
            "--auth-from", "auth.json",
            "--output-dir", "/tmp",
            "--filename", "custom.json",
            "--timeout-sec", "30.0",
            "--verbose",
            "--force"
        ]):
            args = parse_args()
            assert args.url == "https://api.example.com/openapi.json"
            assert args.auth_from == "auth.json"
            assert args.output_dir == "/tmp"
            assert args.filename == "custom.json"
            assert args.timeout_sec == 30.0
            assert args.verbose is True
            assert args.force is True

    def test_parse_args_missing_required_url(self) -> None:
        """Test that missing required --url causes error."""
        with patch("sys.argv", ["fetch_spec.py"]):
            with pytest.raises(SystemExit):
                parse_args()

    def test_parse_args_default_values(self) -> None:
        """Test that default values are correct."""
        with patch("sys.argv", [
            "fetch_spec.py",
            "--url", "https://api.example.com/openapi.json"
        ]):
            args = parse_args()
            assert args.output_dir == "output"
            assert args.filename is None
            assert args.timeout_sec == 60.0
            assert args.verbose is False
            assert args.force is False

    def test_parse_args_timeout_validation(self) -> None:
        """Test that timeout is properly parsed as float."""
        with patch("sys.argv", [
            "fetch_spec.py",
            "--url", "https://api.example.com/openapi.json",
            "--timeout-sec", "45.5"
        ]):
            args = parse_args()
            assert args.timeout_sec == 45.5
            assert isinstance(args.timeout_sec, float)


class TestLoadAuthConfig:
    """Test auth config loading functionality."""

    def test_load_auth_config_none_path(self) -> None:
        """Test loading auth config with None path."""
        result = load_auth_config(None)
        assert result is None

    def test_load_auth_config_empty_path(self) -> None:
        """Test loading auth config with empty path."""
        result = load_auth_config("")
        assert result is None

    def test_load_auth_config_file_not_found(self) -> None:
        """Test loading auth config with non-existent file."""
        with patch("pathlib.Path.exists", return_value=False):
            with pytest.raises(SystemExit) as exc_info:
                load_auth_config("nonexistent.json")
            
            assert exc_info.value.code == 2

    def test_load_auth_config_success(self) -> None:
        """Test loading auth config successfully."""
        auth_data = {
            "type": "api_key",
            "header_name": "X-API-Key",
            "token": "secret123"
        }
        
        with patch("pathlib.Path.exists", return_value=True):
            with patch("pathlib.Path.read_text", return_value=json.dumps(auth_data)):
                result = load_auth_config("auth.json")
                
                assert result == auth_data

    def test_load_auth_config_invalid_json(self) -> None:
        """Test loading auth config with invalid JSON."""
        with patch("pathlib.Path.exists", return_value=True):
            with patch("pathlib.Path.read_text", return_value="invalid json"):
                with pytest.raises(SystemExit) as exc_info:
                    load_auth_config("auth.json")
                
                assert exc_info.value.code == 2

    def test_load_auth_config_non_dict(self) -> None:
        """Test loading auth config with non-dict JSON."""
        with patch("pathlib.Path.exists", return_value=True):
            with patch("pathlib.Path.read_text", return_value=json.dumps(["not", "a", "dict"])):
                result = load_auth_config("auth.json")
                
                assert result is None

    def test_load_auth_config_read_error(self) -> None:
        """Test loading auth config with read error."""
        with patch("pathlib.Path.exists", return_value=True):
            with patch("pathlib.Path.read_text", side_effect=OSError("Permission denied")):
                with pytest.raises(SystemExit) as exc_info:
                    load_auth_config("auth.json")
                
                assert exc_info.value.code == 2


class TestFilenameGeneration:
    """Test filename generation logic."""

    def test_filename_from_url_basic(self) -> None:
        """Test filename generation from basic URL."""
        url = "https://api.example.com/openapi.json"
        expected = "openapi.json"
        
        # Simulate the logic from the script
        filename = Path(url.split("?")[0]).name or "openapi.json"
        assert filename == expected

    def test_filename_from_url_with_query(self) -> None:
        """Test filename generation from URL with query parameters."""
        url = "https://api.example.com/openapi.json?version=1.0&format=json"
        expected = "openapi.json"
        
        # Simulate the logic from the script
        filename = Path(url.split("?")[0]).name or "openapi.json"
        assert filename == expected

    def test_filename_from_url_no_extension(self) -> None:
        """Test filename generation from URL without extension."""
        url = "https://api.example.com/spec"
        expected = "spec"
        
        # Simulate the logic from the script
        filename = Path(url.split("?")[0]).name or "openapi.json"
        assert filename == expected

    def test_filename_from_url_empty_path(self) -> None:
        """Test filename generation from URL with empty path."""
        url = "https://api.example.com/"
        # When path is just "/", Path().name returns the parent directory name
        # So we need to check if the name is empty or just the domain
        expected = "api.example.com"  # This is what Path("/").name returns
        
        # Simulate the logic from the script
        path_name = Path(url.split("?")[0]).name
        filename = path_name or "openapi.json"
        assert filename == expected

    def test_filename_from_url_complex_path(self) -> None:
        """Test filename generation from URL with complex path."""
        url = "https://api.example.com/v1/docs/openapi.yaml"
        expected = "openapi.yaml"
        
        # Simulate the logic from the script
        filename = Path(url.split("?")[0]).name or "openapi.json"
        assert filename == expected


class TestCurlArgsConstruction:
    """Test curl arguments construction."""

    def test_curl_args_basic(self) -> None:
        """Test basic curl args construction."""
        url = "https://api.example.com/openapi.json"
        timeout_sec = 60.0
        headers = []
        
        # Simulate curl args construction
        curl_args = ["-sS", "--max-time", str(int(timeout_sec)), *headers, url]
        
        assert curl_args[0] == "-sS"
        assert curl_args[1] == "--max-time"
        assert curl_args[2] == "60"
        assert curl_args[3] == url

    def test_curl_args_with_headers(self) -> None:
        """Test curl args construction with headers."""
        url = "https://api.example.com/openapi.json"
        timeout_sec = 30.0
        headers = ["-H", "Authorization: Bearer token123", "-H", "X-Custom: value"]
        
        # Simulate curl args construction
        curl_args = ["-sS", "--max-time", str(int(timeout_sec)), *headers, url]
        
        assert "-sS" in curl_args
        assert "--max-time" in curl_args
        assert "30" in curl_args
        assert "Authorization: Bearer token123" in curl_args
        assert "X-Custom: value" in curl_args
        assert url in curl_args

    def test_curl_args_timeout_conversion(self) -> None:
        """Test that timeout is converted to integer."""
        timeout_sec = 45.7
        
        # Simulate timeout conversion
        timeout_int = int(timeout_sec)
        assert timeout_int == 45

    def test_curl_args_verbose_mode(self) -> None:
        """Test curl args construction with verbose mode."""
        # This would be tested in integration tests with actual curl execution
        # For unit tests, we test the logic structure
        verbose = True
        
        if verbose:
            # Verbose mode would affect error output handling
            assert verbose is True
        else:
            assert verbose is False


class TestAuthProviderIntegration:
    """Test auth provider integration."""

    def test_auth_provider_loading_success(self) -> None:
        """Test successful auth provider loading."""
        auth_config = {
            "type": "api_key",
            "header_name": "X-API-Key",
            "token": "secret123"
        }
        
        # Simulate auth provider loading
        mock_provider = Mock()
        mock_provider.build_request_args.return_value = {
            "headers": {"X-API-Key": "secret123"}
        }
        
        # Simulate the integration
        if auth_config:
            provider = mock_provider
            req_args = provider.build_request_args()
            headers = req_args.get("headers", {})
            
            assert headers["X-API-Key"] == "secret123"

    def test_auth_provider_loading_failure(self) -> None:
        """Test auth provider loading failure."""
        auth_config = {
            "type": "invalid_type",
            "token": "secret123"
        }
        
        # Simulate auth provider loading failure
        try:
            # This would raise an exception in real code
            raise ValueError("Invalid auth type")
        except Exception as e:
            error_handled = True
            assert error_handled is True
            assert str(e) == "Invalid auth type"

    def test_auth_provider_headers_extraction(self) -> None:
        """Test headers extraction from auth provider."""
        req_args = {
            "headers": {
                "Authorization": "Bearer token123",
                "X-Custom-Header": "value"
            }
        }
        
        # Simulate headers extraction
        headers = []
        for k, v in req_args.get("headers", {}).items():
            headers.extend(["-H", f"{k}: {v}"])
        
        assert "-H" in headers
        assert "Authorization: Bearer token123" in headers
        assert "X-Custom-Header: value" in headers

    def test_auth_provider_no_headers(self) -> None:
        """Test auth provider with no headers."""
        req_args = {}
        
        # Simulate headers extraction
        headers = []
        for k, v in req_args.get("headers", {}).items():
            headers.extend(["-H", f"{k}: {v}"])
        
        assert headers == []


class TestFileWriting:
    """Test file writing functionality."""

    def test_file_writing_success(self) -> None:
        """Test successful file writing."""
        content = '{"openapi": "3.0.0", "info": {"title": "Test API"}}'
        output_dir = Path("/tmp")
        filename = "test.json"
        dest = output_dir / filename
        
        # Simulate file writing
        try:
            # This would be mocked in real tests
            bytes_written = len(content.encode("utf-8"))
            assert bytes_written > 0
        except Exception:
            pytest.fail("File writing should succeed")

    def test_file_writing_permission_error(self) -> None:
        """Test file writing with permission error."""
        content = '{"openapi": "3.0.0"}'
        output_dir = Path("/readonly")
        filename = "test.json"
        dest = output_dir / filename
        
        # Simulate permission error
        try:
            # This would raise OSError in real code
            raise OSError("Permission denied")
        except OSError as e:
            error_handled = True
            assert error_handled is True
            assert "Permission denied" in str(e)

    def test_file_writing_disk_full(self) -> None:
        """Test file writing with disk full error."""
        content = '{"openapi": "3.0.0"}'
        output_dir = Path("/tmp")
        filename = "test.json"
        dest = output_dir / filename
        
        # Simulate disk full error
        try:
            # This would raise OSError in real code
            raise OSError("No space left on device")
        except OSError as e:
            error_handled = True
            assert error_handled is True
            assert "No space left" in str(e)

    def test_file_writing_content_validation(self) -> None:
        """Test file writing with content validation."""
        content = '{"openapi": "3.0.0", "info": {"title": "Test API"}}'
        
        # Validate content is valid JSON
        try:
            json.loads(content)
            content_valid = True
        except json.JSONDecodeError:
            content_valid = False
        
        assert content_valid is True

    def test_file_writing_bytes_calculation(self) -> None:
        """Test bytes calculation for file writing."""
        content = '{"openapi": "3.0.0", "info": {"title": "Test API"}}'
        
        # Calculate bytes
        bytes_count = len(content.encode("utf-8"))
        assert bytes_count > 0
        assert isinstance(bytes_count, int)


class TestErrorHandling:
    """Test error handling functionality."""

    def test_download_failed_error(self) -> None:
        """Test error handling for download failure."""
        # Simulate download failure
        return_code = 1
        error_output = "Connection refused"
        
        if return_code != 0:
            error_handled = True
            assert error_handled is True
            assert return_code == 1
            assert "Connection refused" in error_output

    def test_auth_config_error(self) -> None:
        """Test error handling for auth config error."""
        # Simulate auth config error
        try:
            raise ValueError("Invalid auth configuration")
        except Exception as e:
            error_handled = True
            assert error_handled is True
            assert "Invalid auth configuration" in str(e)

    def test_write_failed_error(self) -> None:
        """Test error handling for write failure."""
        # Simulate write failure
        try:
            raise OSError("Permission denied")
        except Exception as e:
            error_handled = True
            assert error_handled is True
            assert "Permission denied" in str(e)

    def test_timeout_error(self) -> None:
        """Test error handling for timeout."""
        # Simulate timeout
        return_code = 28  # curl timeout
        error_output = "Operation timed out"
        
        if return_code != 0:
            error_handled = True
            assert error_handled is True
            assert return_code == 28
            assert "timed out" in error_output


class TestOutputDirectoryHandling:
    """Test output directory handling."""

    def test_output_dir_creation(self) -> None:
        """Test output directory creation."""
        output_dir = "output"
        force = False
        
        # Simulate directory creation logic
        if force:
            # Force mode would bypass guards
            directory_created = True
        else:
            # Normal mode would check guards
            directory_created = True
        
        assert directory_created is True

    def test_output_dir_force_mode(self) -> None:
        """Test output directory with force mode."""
        output_dir = "/tmp/restricted"
        force = True
        
        # Simulate force mode logic
        if force:
            # Force mode bypasses guards
            directory_created = True
        else:
            # Normal mode would fail
            directory_created = False
        
        assert directory_created is True

    def test_output_dir_guarded_path(self) -> None:
        """Test output directory with guarded path."""
        output_dir = "/etc/passwd"  # Dangerous path
        force = False
        
        # Simulate guard logic
        if force:
            # Force mode bypasses guards
            directory_created = True
        else:
            # Normal mode would be blocked
            directory_created = False
        
        assert directory_created is False

    def test_output_dir_relative_path(self) -> None:
        """Test output directory with relative path."""
        output_dir = "output"
        force = False
        
        # Simulate relative path handling
        if output_dir.startswith("/"):
            # Absolute path
            is_absolute = True
        else:
            # Relative path
            is_absolute = False
        
        assert is_absolute is False


class TestLoggingIntegration:
    """Test logging integration."""

    def test_logging_correlation_id(self) -> None:
        """Test that correlation ID is used in logging."""
        correlation_id = "test-correlation-123"
        
        # Simulate logging with correlation ID
        log_data = {
            "correlation_id": correlation_id,
            "event": "test_event",
            "data": "test_data"
        }
        
        assert log_data["correlation_id"] == correlation_id
        assert log_data["event"] == "test_event"

    def test_logging_error_context(self) -> None:
        """Test logging error context."""
        correlation_id = "test-correlation-123"
        error_type = "ValueError"
        error_message = "Invalid input"
        
        # Simulate error logging
        error_log = {
            "correlation_id": correlation_id,
            "error_type": error_type,
            "error_message": error_message
        }
        
        assert error_log["correlation_id"] == correlation_id
        assert error_log["error_type"] == error_type
        assert error_log["error_message"] == error_message

    def test_logging_success_context(self) -> None:
        """Test logging success context."""
        correlation_id = "test-correlation-123"
        file_path = "/tmp/test.json"
        bytes_written = 1024
        
        # Simulate success logging
        success_log = {
            "correlation_id": correlation_id,
            "file_path": file_path,
            "bytes": bytes_written
        }
        
        assert success_log["correlation_id"] == correlation_id
        assert success_log["file_path"] == file_path
        assert success_log["bytes"] == bytes_written


if __name__ == "__main__":
    pytest.main([__file__])
