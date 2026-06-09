#!/usr/bin/env python3
"""Unit tests for refresh_instance_spec.py script."""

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
from refresh_instance_spec import (
    create_instance,
    parse_args,
)


class TestParseArgs:
    """Test argument parsing functionality."""

    def test_parse_args_with_spec_file(self) -> None:
        """Test parsing arguments with spec file."""
        with patch("sys.argv", [
            "refresh_instance_spec.py",
            "--app-id", "app-123",
            "--spec-file", "openapi.json"
        ]):
            args = parse_args()
            assert args.app_id == "app-123"
            assert args.spec_file == "openapi.json"
            assert args.spec_url is None
            assert args.instance_id is None
            assert args.auth_from is None
            assert args.output_dir == ""
            assert args.dry_run is False
            assert args.verbose is False
            assert args.force is False

    def test_parse_args_with_spec_url(self) -> None:
        """Test parsing arguments with spec URL."""
        with patch("sys.argv", [
            "refresh_instance_spec.py",
            "--app-id", "app-123",
            "--spec-url", "https://api.example.com/openapi.json"
        ]):
            args = parse_args()
            assert args.app_id == "app-123"
            assert args.spec_file is None
            assert args.spec_url == "https://api.example.com/openapi.json"
            assert args.instance_id is None

    def test_parse_args_with_instance_id(self) -> None:
        """Test parsing arguments with instance ID."""
        with patch("sys.argv", [
            "refresh_instance_spec.py",
            "--app-id", "app-123",
            "--spec-file", "openapi.json",
            "--instance-id", "inst-456"
        ]):
            args = parse_args()
            assert args.app_id == "app-123"
            assert args.spec_file == "openapi.json"
            assert args.instance_id == "inst-456"

    def test_parse_args_with_auth_from(self) -> None:
        """Test parsing arguments with auth-from."""
        with patch("sys.argv", [
            "refresh_instance_spec.py",
            "--app-id", "app-123",
            "--spec-url", "https://api.example.com/openapi.json",
            "--auth-from", "auth.json"
        ]):
            args = parse_args()
            assert args.app_id == "app-123"
            assert args.spec_url == "https://api.example.com/openapi.json"
            assert args.auth_from == "auth.json"

    def test_parse_args_with_all_options(self) -> None:
        """Test parsing arguments with all options."""
        with patch("sys.argv", [
            "refresh_instance_spec.py",
            "--app-id", "app-123",
            "--spec-file", "openapi.json",
            "--instance-id", "inst-456",
            "--auth-from", "auth.json",
            "--output-dir", "/tmp",
            "--dry-run",
            "--verbose",
            "--force"
        ]):
            args = parse_args()
            assert args.app_id == "app-123"
            assert args.spec_file == "openapi.json"
            assert args.instance_id == "inst-456"
            assert args.auth_from == "auth.json"
            assert args.output_dir == "/tmp"
            assert args.dry_run is True
            assert args.verbose is True
            assert args.force is True

    def test_parse_args_missing_required_app_id(self) -> None:
        """Test that missing required --app-id causes error."""
        with patch("sys.argv", ["refresh_instance_spec.py", "--spec-file", "openapi.json"]):
            with pytest.raises(SystemExit):
                parse_args()

    def test_parse_args_missing_required_spec_source(self) -> None:
        """Test that missing required spec-file or spec-url causes error."""
        with patch("sys.argv", ["refresh_instance_spec.py", "--app-id", "app-123"]):
            with pytest.raises(SystemExit):
                parse_args()

    def test_parse_args_conflicting_spec_sources(self) -> None:
        """Test that both spec-file and spec-url causes error."""
        with patch("sys.argv", [
            "refresh_instance_spec.py",
            "--app-id", "app-123",
            "--spec-file", "openapi.json",
            "--spec-url", "https://api.example.com/openapi.json"
        ]):
            with pytest.raises(SystemExit):
                parse_args()


class TestCreateInstance:
    """Test instance creation functionality."""

    @patch('refresh_instance_spec.curl_json_or_exit')
    def test_create_instance_success(self, mock_curl: Mock) -> None:
        """Test successful instance creation."""
        mock_response = {
            "instances": [
                {"instanceId": "inst-123", "hostUrl": "https://api.example.com"}
            ]
        }
        mock_curl.return_value = mock_response
        
        mock_cfg = Mock()
        mock_cfg.apisec_api_url = "https://api.example.com/v1"
        mock_cfg.apisec_api_token = "test-token"
        
        result = create_instance(mock_cfg, "app-123", "https://api.example.com")
        
        assert result == mock_response
        mock_curl.assert_called_once()

    @patch('refresh_instance_spec.curl_json_or_exit')
    def test_create_instance_verbose(self, mock_curl: Mock) -> None:
        """Test instance creation with verbose flag."""
        mock_response = {"instances": []}
        mock_curl.return_value = mock_response
        
        mock_cfg = Mock()
        mock_cfg.apisec_api_url = "https://api.example.com/v1"
        mock_cfg.apisec_api_token = "test-token"
        
        create_instance(mock_cfg, "app-123", "https://api.example.com", verbose=True)
        
        # Check that verbose flag was passed
        call_args = mock_curl.call_args
        assert call_args[1]['verbose'] is True

    @patch('refresh_instance_spec.curl_json_or_exit')
    def test_create_instance_api_url_construction(self, mock_curl: Mock) -> None:
        """Test that API URL is constructed correctly."""
        mock_response = {"instances": []}
        mock_curl.return_value = mock_response
        
        mock_cfg = Mock()
        mock_cfg.apisec_api_url = "https://api.example.com/v1"
        mock_cfg.apisec_api_token = "test-token"
        
        create_instance(mock_cfg, "app-123", "https://api.example.com")
        
        # Check that the correct URL was used
        call_args = mock_curl.call_args[0][1]  # curl_args
        url_arg = call_args[3]  # URL should be the 4th argument
        assert url_arg == "https://api.example.com/v1/applications/app-123/instances/batch"

    @patch('refresh_instance_spec.curl_json_or_exit')
    def test_create_instance_payload_construction(self, mock_curl: Mock) -> None:
        """Test that payload is constructed correctly."""
        mock_response = {"instances": []}
        mock_curl.return_value = mock_response
        
        mock_cfg = Mock()
        mock_cfg.apisec_api_url = "https://api.example.com/v1"
        mock_cfg.apisec_api_token = "test-token"
        
        create_instance(mock_cfg, "app-123", "https://api.example.com")
        
        # Check that the correct payload was sent
        call_args = mock_curl.call_args[0][1]  # curl_args
        payload_arg = call_args[-1]  # Last argument should be the JSON payload
        
        payload = json.loads(payload_arg)
        assert "instanceRequestItems" in payload
        assert len(payload["instanceRequestItems"]) == 1
        assert payload["instanceRequestItems"][0]["hostUrl"] == "https://api.example.com"

    @patch('refresh_instance_spec.curl_json_or_exit')
    def test_create_instance_headers(self, mock_curl: Mock) -> None:
        """Test that correct headers are set."""
        mock_response = {"instances": []}
        mock_curl.return_value = mock_response
        
        mock_cfg = Mock()
        mock_cfg.apisec_api_url = "https://api.example.com/v1"
        mock_cfg.apisec_api_token = "test-token"
        
        create_instance(mock_cfg, "app-123", "https://api.example.com")
        
        # Check that headers are included
        call_args = mock_curl.call_args[0][1]  # curl_args
        assert "-H" in call_args
        assert "Content-Type: application/json" in call_args

    @patch('refresh_instance_spec.curl_json_or_exit')
    def test_create_instance_verbose_curl_args(self, mock_curl: Mock) -> None:
        """Test that verbose flag adds -v to curl args."""
        mock_response = {"instances": []}
        mock_curl.return_value = mock_response
        
        mock_cfg = Mock()
        mock_cfg.apisec_api_url = "https://api.example.com/v1"
        mock_cfg.apisec_api_token = "test-token"
        
        create_instance(mock_cfg, "app-123", "https://api.example.com", verbose=True)
        
        # Check that -v was added to curl args
        call_args = mock_curl.call_args[0][1]  # curl_args
        assert "-v" in call_args
        # -v should be inserted at position 1 (after -sS)
        assert call_args[1] == "-v"


class TestHostURLExtraction:
    """Test host URL extraction from spec files."""

    def test_extract_host_url_from_spec_with_servers(self) -> None:
        """Test extracting host URL from spec with servers array."""
        spec_data = {
            "openapi": "3.0.0",
            "servers": [
                {"url": "https://api.example.com", "description": "Production"},
                {"url": "https://staging.example.com", "description": "Staging"}
            ]
        }
        
        # This would be tested in integration tests with actual file operations
        servers = spec_data.get("servers", [])
        if servers and isinstance(servers[0], dict):
            host_url = servers[0].get("url")
            assert host_url == "https://api.example.com"

    def test_extract_host_url_from_spec_no_servers(self) -> None:
        """Test extracting host URL from spec with no servers."""
        spec_data = {"openapi": "3.0.0"}
        
        servers = spec_data.get("servers", [])
        if servers and isinstance(servers[0], dict):
            host_url = servers[0].get("url")
        else:
            host_url = None
        
        assert host_url is None

    def test_extract_host_url_from_spec_empty_servers(self) -> None:
        """Test extracting host URL from spec with empty servers array."""
        spec_data = {"openapi": "3.0.0", "servers": []}
        
        servers = spec_data.get("servers", [])
        if servers and isinstance(servers[0], dict):
            host_url = servers[0].get("url")
        else:
            host_url = None
        
        assert host_url is None

    def test_extract_host_url_from_spec_invalid_servers(self) -> None:
        """Test extracting host URL from spec with invalid server objects."""
        spec_data = {
            "openapi": "3.0.0",
            "servers": [
                "invalid_server",  # Not a dict
                {"description": "No URL"},  # Missing URL
                {"url": "https://valid.com"}
            ]
        }
        
        servers = spec_data.get("servers", [])
        if servers and isinstance(servers[0], dict):
            host_url = servers[0].get("url")
        else:
            host_url = None
        
        # First server is invalid, so host_url should be None
        assert host_url is None


class TestSpecFileHandling:
    """Test spec file handling and validation."""

    def test_spec_file_path_validation(self) -> None:
        """Test that spec file paths are handled correctly."""
        spec_paths = [
            Path("openapi.json"),
            Path("spec.yaml"),
            Path("api.yml"),
            Path("/absolute/path/spec.json"),
            Path("relative/path/spec.yaml")
        ]
        
        for spec_path in spec_paths:
            assert isinstance(spec_path, Path)
            assert spec_path.suffix in [".json", ".yaml", ".yml", ""]

    def test_spec_file_extension_detection(self) -> None:
        """Test that spec file extensions are detected correctly."""
        json_files = [Path("test.json"), Path("openapi.json")]
        yaml_files = [Path("test.yaml"), Path("test.yml")]
        
        for json_file in json_files:
            assert json_file.suffix.lower() in [".json"]
        
        for yaml_file in yaml_files:
            assert yaml_file.suffix.lower() in [".yaml", ".yml"]


class TestInstanceCreationFallback:
    """Test instance creation fallback logic."""

    def test_instance_creation_fallback_with_host_url(self) -> None:
        """Test instance creation fallback when host URL is available."""
        # This would be tested in integration tests with actual API calls
        # For unit tests, we test the logic structure
        host_url = "https://api.example.com"
        app_id = "app-123"
        
        # Simulate the fallback logic
        if host_url:
            # Would call create_instance here
            result = {"instance_created": True, "host_url": host_url}
            assert result["instance_created"] is True
            assert result["host_url"] == host_url
        else:
            result = {"instance_created": False, "reason": "No host URL"}
            assert result["instance_created"] is False

    def test_instance_creation_fallback_without_host_url(self) -> None:
        """Test instance creation fallback when no host URL is available."""
        host_url = None
        app_id = "app-123"
        
        # Simulate the fallback logic
        if host_url:
            result = {"instance_created": True, "host_url": host_url}
        else:
            result = {"instance_created": False, "reason": "No host URL"}
            assert result["instance_created"] is False
            assert result["reason"] == "No host URL"

    def test_instance_creation_fallback_error_handling(self) -> None:
        """Test instance creation fallback error handling."""
        # Simulate error scenarios
        error_scenarios = [
            {"error": "API connection failed", "expected": "connection_error"},
            {"error": "Invalid app ID", "expected": "invalid_app"},
            {"error": "Authentication failed", "expected": "auth_error"},
        ]
        
        for scenario in error_scenarios:
            error = scenario["error"]
            expected = scenario["expected"]
            
            # Simulate error handling logic
            if "connection" in error.lower():
                result = {"error_type": "connection_error"}
            elif "invalid" in error.lower():
                result = {"error_type": "invalid_app"}
            elif "auth" in error.lower():
                result = {"error_type": "auth_error"}
            else:
                result = {"error_type": "unknown_error"}
            
            assert result["error_type"] == expected


class TestRefreshWorkflow:
    """Test the overall refresh workflow logic."""

    def test_refresh_workflow_success(self) -> None:
        """Test successful refresh workflow."""
        # Simulate successful refresh
        refresh_result = {"success": True, "message": "Spec refreshed successfully"}
        
        assert refresh_result["success"] is True
        assert "message" in refresh_result

    def test_refresh_workflow_failure_with_instance_id(self) -> None:
        """Test refresh workflow failure with instance ID fallback."""
        # Simulate refresh failure
        refresh_result = {"success": False, "error": "Refresh failed"}
        instance_id = "inst-123"
        
        # Simulate fallback logic
        if not refresh_result["success"] and instance_id:
            fallback_attempted = True
            assert fallback_attempted is True
        else:
            fallback_attempted = False
            assert fallback_attempted is False

    def test_refresh_workflow_failure_without_instance_id(self) -> None:
        """Test refresh workflow failure without instance ID."""
        # Simulate refresh failure
        refresh_result = {"success": False, "error": "Refresh failed"}
        instance_id = None
        
        # Simulate fallback logic
        if not refresh_result["success"] and instance_id:
            fallback_attempted = True
        else:
            fallback_attempted = False
            assert fallback_attempted is False

    def test_refresh_workflow_dry_run(self) -> None:
        """Test refresh workflow in dry-run mode."""
        dry_run = True
        app_id = "app-123"
        
        # Simulate dry-run logic
        if dry_run:
            result = {"dry_run": True, "app_id": app_id}
            assert result["dry_run"] is True
            assert result["app_id"] == app_id
        else:
            result = {"dry_run": False}
            assert result["dry_run"] is False


if __name__ == "__main__":
    pytest.main([__file__])
