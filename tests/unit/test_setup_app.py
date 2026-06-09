#!/usr/bin/env python3
"""Unit tests for setup_app.py script."""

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
from setup_app import (
    create_application,
    create_instances,
    get_existing_instances,
    interactive_instance_selection,
    parse_args,
    parse_openapi_spec,
    show_spec_analysis,
)


class TestParseArgs:
    """Test argument parsing functionality."""

    def test_parse_args_new_app_with_spec_file(self) -> None:
        """Test parsing arguments for new app with spec file."""
        with patch("sys.argv", [
            "setup_app.py",
            "--interactive",
            "--app-name", "Test API",
            "--spec-file", "openapi.json"
        ]):
            args = parse_args()
            assert args.interactive is True
            assert args.app_name == "Test API"
            assert args.app_id is None
            assert args.spec_file == "openapi.json"
            assert args.spec_url is None
            assert args.auth_from is None
            assert args.output_dir == ""
            assert args.verbose is False
            assert args.force is False

    def test_parse_args_existing_app_with_spec_url(self) -> None:
        """Test parsing arguments for existing app with spec URL."""
        with patch("sys.argv", [
            "setup_app.py",
            "--app-id", "app-123",
            "--spec-url", "https://api.example.com/openapi.json"
        ]):
            args = parse_args()
            assert args.interactive is False
            assert args.app_name is None
            assert args.app_id == "app-123"
            assert args.spec_file is None
            assert args.spec_url == "https://api.example.com/openapi.json"
            assert args.auth_from is None

    def test_parse_args_with_auth_and_options(self) -> None:
        """Test parsing arguments with auth and all options."""
        with patch("sys.argv", [
            "setup_app.py",
            "--interactive",
            "--app-name", "Test API",
            "--spec-file", "openapi.json",
            "--auth-from", "auth.json",
            "--output-dir", "/tmp",
            "--verbose",
            "--force"
        ]):
            args = parse_args()
            assert args.interactive is True
            assert args.app_name == "Test API"
            assert args.spec_file == "openapi.json"
            assert args.auth_from == "auth.json"
            assert args.output_dir == "/tmp"
            assert args.verbose is True
            assert args.force is True

    def test_parse_args_missing_required_app_identifier(self) -> None:
        """Test that missing app-name or app-id causes error."""
        with patch("sys.argv", ["setup_app.py", "--spec-file", "openapi.json"]):
            with pytest.raises(SystemExit):
                parse_args()

    def test_parse_args_missing_required_spec_source(self) -> None:
        """Test that missing spec-file or spec-url causes error."""
        with patch("sys.argv", ["setup_app.py", "--app-name", "Test API"]):
            with pytest.raises(SystemExit):
                parse_args()

    def test_parse_args_conflicting_app_identifiers(self) -> None:
        """Test that both app-name and app-id causes error."""
        with patch("sys.argv", [
            "setup_app.py",
            "--app-name", "Test API",
            "--app-id", "app-123",
            "--spec-file", "openapi.json"
        ]):
            with pytest.raises(SystemExit):
                parse_args()


class TestParseOpenAPISpec:
    """Test OpenAPI spec parsing functionality."""

    def test_parse_json_spec_with_servers(self) -> None:
        """Test parsing JSON spec with servers array."""
        spec_data = {
            "openapi": "3.0.0",
            "info": {
                "title": "Test API",
                "version": "1.0.0"
            },
            "servers": [
                {"url": "https://api.example.com", "description": "Production"},
                {"url": "https://staging.example.com", "description": "Staging"}
            ]
        }
        
        with patch("pathlib.Path.open", create=True) as mock_open:
            with patch("json.load", return_value=spec_data):
                mock_file = mock_open.return_value.__enter__.return_value
                result = parse_openapi_spec(Path("test.json"))
                
                assert result["title"] == "Test API"
                assert result["version"] == "1.0.0"
                assert result["host_urls"] == ["https://api.example.com", "https://staging.example.com"]
                assert "spec" in result

    def test_parse_spec_no_servers(self) -> None:
        """Test parsing spec with no servers array."""
        spec_data = {
            "openapi": "3.0.0",
            "info": {"title": "Test API", "version": "1.0.0"}
        }
        
        with patch("pathlib.Path.open", create=True) as mock_open:
            with patch("json.load", return_value=spec_data):
                mock_file = mock_open.return_value.__enter__.return_value
                result = parse_openapi_spec(Path("test.json"))
                
                assert result["title"] == "Test API"
                assert result["version"] == "1.0.0"
                assert result["host_urls"] == []

    def test_parse_spec_empty_servers(self) -> None:
        """Test parsing spec with empty servers array."""
        spec_data = {
            "openapi": "3.0.0",
            "info": {"title": "Test API", "version": "1.0.0"},
            "servers": []
        }
        
        with patch("pathlib.Path.open", create=True) as mock_open:
            with patch("json.load", return_value=spec_data):
                mock_file = mock_open.return_value.__enter__.return_value
                result = parse_openapi_spec(Path("test.json"))
                
                assert result["host_urls"] == []

    def test_parse_spec_missing_info(self) -> None:
        """Test parsing spec with missing info section."""
        spec_data = {"openapi": "3.0.0", "servers": [{"url": "https://api.example.com"}]}
        
        with patch("pathlib.Path.open", create=True) as mock_open:
            with patch("json.load", return_value=spec_data):
                mock_file = mock_open.return_value.__enter__.return_value
                result = parse_openapi_spec(Path("test.json"))
                
                assert result["title"] == "Unknown API"
                assert result["version"] == "Unknown"
                assert result["host_urls"] == ["https://api.example.com"]

    def test_parse_spec_invalid_server_objects(self) -> None:
        """Test parsing spec with invalid server objects."""
        spec_data = {
            "openapi": "3.0.0",
            "servers": [
                {"url": "https://api.example.com"},
                "invalid_server",  # Not a dict
                {"description": "No URL"},  # Missing URL
                {"url": "https://valid.com"}
            ]
        }
        
        with patch("pathlib.Path.open", create=True) as mock_open:
            with patch("json.load", return_value=spec_data):
                mock_file = mock_open.return_value.__enter__.return_value
                result = parse_openapi_spec(Path("test.json"))
                
                # Should only include valid server objects with URLs
                assert result["host_urls"] == ["https://api.example.com", "https://valid.com"]

    def test_parse_spec_file_not_found(self) -> None:
        """Test parsing spec file that doesn't exist."""
        with patch("pathlib.Path.open", side_effect=FileNotFoundError("File not found")):
            with pytest.raises(SystemExit) as exc_info:
                parse_openapi_spec(Path("nonexistent.json"))
            
            assert exc_info.value.code == 2

    def test_parse_spec_invalid_json(self) -> None:
        """Test parsing invalid JSON spec."""
        with patch("pathlib.Path.open", create=True) as mock_open:
            with patch("json.load", side_effect=json.JSONDecodeError("Invalid JSON", "doc", 0)):
                mock_file = mock_open.return_value.__enter__.return_value
                with pytest.raises(SystemExit) as exc_info:
                    parse_openapi_spec(Path("invalid.json"))
                
                assert exc_info.value.code == 2


class TestShowSpecAnalysis:
    """Test spec analysis display functionality."""

    def test_show_spec_analysis_with_servers(self, capsys) -> None:
        """Test displaying spec analysis with servers."""
        spec_info = {
            "title": "Test API",
            "version": "1.0.0",
            "host_urls": ["https://api.example.com", "https://staging.example.com"]
        }
        
        show_spec_analysis(spec_info)
        
        captured = capsys.readouterr()
        assert "OpenAPI Spec Analysis:" in captured.out
        assert "Title: Test API" in captured.out
        assert "Version: 1.0.0" in captured.out
        assert "Found 2 server URLs:" in captured.out
        assert "1. https://api.example.com" in captured.out
        assert "2. https://staging.example.com" in captured.out

    def test_show_spec_analysis_no_servers(self, capsys) -> None:
        """Test displaying spec analysis with no servers."""
        spec_info = {
            "title": "Test API",
            "version": "1.0.0",
            "host_urls": []
        }
        
        show_spec_analysis(spec_info)
        
        captured = capsys.readouterr()
        assert "Found 0 server URLs:" in captured.out

    def test_show_spec_analysis_unknown_info(self, capsys) -> None:
        """Test displaying spec analysis with unknown title/version."""
        spec_info = {
            "title": "Unknown API",
            "version": "Unknown",
            "host_urls": ["https://api.example.com"]
        }
        
        show_spec_analysis(spec_info)
        
        captured = capsys.readouterr()
        assert "Title: Unknown API" in captured.out
        assert "Version: Unknown" in captured.out


class TestInteractiveInstanceSelection:
    """Test interactive instance selection functionality."""

    def test_interactive_selection_empty_urls(self, capsys) -> None:
        """Test interactive selection with empty URLs."""
        with patch("builtins.input") as mock_input:
            result = interactive_instance_selection([])
            
            assert result == []
            captured = capsys.readouterr()
            assert "No server URLs found in spec" in captured.out

    def test_interactive_selection_all_yes(self) -> None:
        """Test interactive selection with all yes responses."""
        host_urls = ["https://api1.com", "https://api2.com"]
        
        with patch("builtins.input", side_effect=["y", "yes"]):
            result = interactive_instance_selection(host_urls)
            
            assert result == host_urls

    def test_interactive_selection_all_no(self) -> None:
        """Test interactive selection with all no responses."""
        host_urls = ["https://api1.com", "https://api2.com"]
        
        with patch("builtins.input", side_effect=["n", "no"]):
            result = interactive_instance_selection(host_urls)
            
            assert result == []

    def test_interactive_selection_mixed_responses(self) -> None:
        """Test interactive selection with mixed responses."""
        host_urls = ["https://api1.com", "https://api2.com", "https://api3.com"]
        
        with patch("builtins.input", side_effect=["y", "n", ""]):  # Empty string = yes
            result = interactive_instance_selection(host_urls)
            
            assert result == ["https://api1.com", "https://api3.com"]

    def test_interactive_selection_case_insensitive(self) -> None:
        """Test interactive selection is case insensitive."""
        host_urls = ["https://api1.com", "https://api2.com"]
        
        with patch("builtins.input", side_effect=["Y", "YES"]):
            result = interactive_instance_selection(host_urls)
            
            assert result == host_urls

    def test_interactive_selection_whitespace_handling(self) -> None:
        """Test interactive selection handles whitespace."""
        host_urls = ["https://api1.com", "https://api2.com"]
        
        with patch("builtins.input", side_effect=["  y  ", "  n  "]):
            result = interactive_instance_selection(host_urls)
            
            assert result == ["https://api1.com"]


class TestCreateApplication:
    """Test application creation functionality."""

    @patch('setup_app.curl_json_or_exit')
    def test_create_application_success(self, mock_curl: Mock) -> None:
        """Test successful application creation."""
        mock_response = {
            "applicationId": "app-123",
            "applicationName": "Test API"
        }
        mock_curl.return_value = mock_response
        
        mock_cfg = Mock()
        mock_cfg.apisec_api_url = "https://api.example.com/v1"
        mock_cfg.apisec_api_token = "test-token"
        
        spec_path = Path("test.json")
        result = create_application(mock_cfg, "Test API", spec_path, "corr-123")
        
        assert result == mock_response
        mock_curl.assert_called_once()

    @patch('setup_app.curl_json_or_exit')
    def test_create_application_missing_app_id(self, mock_curl: Mock) -> None:
        """Test application creation with missing applicationId."""
        mock_response = {"applicationName": "Test API"}  # Missing applicationId
        mock_curl.return_value = mock_response
        
        mock_cfg = Mock()
        mock_cfg.apisec_api_url = "https://api.example.com/v1"
        mock_cfg.apisec_api_token = "test-token"
        
        spec_path = Path("test.json")
        with pytest.raises(SystemExit) as exc_info:
            create_application(mock_cfg, "Test API", spec_path, "corr-123")
        
        assert exc_info.value.code == 3

    @patch('setup_app.curl_json_or_exit')
    def test_create_application_alternative_id_field(self, mock_curl: Mock) -> None:
        """Test application creation with alternative application_id field."""
        mock_response = {
            "application_id": "app-123",  # Alternative field name
            "applicationName": "Test API"
        }
        mock_curl.return_value = mock_response
        
        mock_cfg = Mock()
        mock_cfg.apisec_api_url = "https://api.example.com/v1"
        mock_cfg.apisec_api_token = "test-token"
        
        spec_path = Path("test.json")
        result = create_application(mock_cfg, "Test API", spec_path, "corr-123")
        
        assert result == mock_response

    @patch('setup_app.curl_json_or_exit')
    def test_create_application_api_url_construction(self, mock_curl: Mock) -> None:
        """Test that API URL is constructed correctly."""
        mock_response = {"applicationId": "app-123"}
        mock_curl.return_value = mock_response
        
        mock_cfg = Mock()
        mock_cfg.apisec_api_url = "https://api.example.com/v1"
        mock_cfg.apisec_api_token = "test-token"
        
        spec_path = Path("test.json")
        create_application(mock_cfg, "Test API", spec_path, "corr-123")
        
        # Check that the correct URL was used
        call_args = mock_curl.call_args[0][1]  # curl_args
        url_arg = call_args[3]  # URL should be the 4th argument
        assert url_arg == "https://api.example.com/v1/applications/oas"


class TestGetExistingInstances:
    """Test existing instances fetching functionality."""

    def test_get_existing_instances_returns_empty(self) -> None:
        """Test that get_existing_instances returns empty list (not implemented)."""
        mock_cfg = Mock()
        result = get_existing_instances(mock_cfg, "app-123", "corr-123")
        
        assert result == []


class TestCreateInstances:
    """Test instance creation functionality."""

    @patch('setup_app.curl_json_or_exit')
    def test_create_instances_success(self, mock_curl: Mock) -> None:
        """Test successful instance creation."""
        mock_response = {
            "instances": [
                {"instanceId": "inst-1", "hostUrl": "https://api1.com"},
                {"instanceId": "inst-2", "hostUrl": "https://api2.com"}
            ]
        }
        mock_curl.return_value = mock_response
        
        mock_cfg = Mock()
        mock_cfg.apisec_api_url = "https://api.example.com/v1"
        mock_cfg.apisec_api_token = "test-token"
        
        host_urls = ["https://api1.com", "https://api2.com"]
        result = create_instances(mock_cfg, "app-123", host_urls, "corr-123")
        
        assert result == ["inst-1", "inst-2"]
        mock_curl.assert_called_once()

    @patch('setup_app.curl_json_or_exit')
    def test_create_instances_empty_urls(self, mock_curl: Mock) -> None:
        """Test instance creation with empty host URLs."""
        mock_cfg = Mock()
        result = create_instances(mock_cfg, "app-123", [], "corr-123")
        
        assert result == []
        mock_curl.assert_not_called()

    @patch('setup_app.curl_json_or_exit')
    def test_create_instances_no_instances_in_response(self, mock_curl: Mock) -> None:
        """Test instance creation with no instances in response."""
        mock_response = {"instances": []}
        mock_curl.return_value = mock_response
        
        mock_cfg = Mock()
        mock_cfg.apisec_api_url = "https://api.example.com/v1"
        mock_cfg.apisec_api_token = "test-token"
        
        host_urls = ["https://api1.com"]
        result = create_instances(mock_cfg, "app-123", host_urls, "corr-123")
        
        assert result == []

    @patch('setup_app.curl_json_or_exit')
    def test_create_instances_missing_instance_ids(self, mock_curl: Mock) -> None:
        """Test instance creation with missing instance IDs."""
        mock_response = {
            "instances": [
                {"hostUrl": "https://api1.com"},  # Missing instanceId
                {"instanceId": "inst-2", "hostUrl": "https://api2.com"}
            ]
        }
        mock_curl.return_value = mock_response
        
        mock_cfg = Mock()
        mock_cfg.apisec_api_url = "https://api.example.com/v1"
        mock_cfg.apisec_api_token = "test-token"
        
        host_urls = ["https://api1.com", "https://api2.com"]
        result = create_instances(mock_cfg, "app-123", host_urls, "corr-123")
        
        assert result == ["", "inst-2"]  # Empty string for missing ID

    @patch('setup_app.curl_json_or_exit')
    def test_create_instances_api_url_construction(self, mock_curl: Mock) -> None:
        """Test that API URL is constructed correctly."""
        mock_response = {"instances": []}
        mock_curl.return_value = mock_response
        
        mock_cfg = Mock()
        mock_cfg.apisec_api_url = "https://api.example.com/v1"
        mock_cfg.apisec_api_token = "test-token"
        
        host_urls = ["https://api1.com"]
        create_instances(mock_cfg, "app-123", host_urls, "corr-123")
        
        # Check that the correct URL was used
        call_args = mock_curl.call_args[0][1]  # curl_args
        url_arg = call_args[3]  # URL should be the 4th argument
        assert url_arg == "https://api.example.com/v1/applications/app-123/instances/batch"

    @patch('setup_app.curl_json_or_exit')
    def test_create_instances_payload_construction(self, mock_curl: Mock) -> None:
        """Test that payload is constructed correctly."""
        mock_response = {"instances": []}
        mock_curl.return_value = mock_response
        
        mock_cfg = Mock()
        mock_cfg.apisec_api_url = "https://api.example.com/v1"
        mock_cfg.apisec_api_token = "test-token"
        
        host_urls = ["https://api1.com", "https://api2.com"]
        create_instances(mock_cfg, "app-123", host_urls, "corr-123")
        
        # Check that the correct payload was sent
        call_args = mock_curl.call_args[0][1]  # curl_args
        payload_arg = call_args[-1]  # Last argument should be the JSON payload
        
        payload = json.loads(payload_arg)
        assert "instanceRequestItems" in payload
        assert len(payload["instanceRequestItems"]) == 2
        assert payload["instanceRequestItems"][0]["hostUrl"] == "https://api1.com"
        assert payload["instanceRequestItems"][1]["hostUrl"] == "https://api2.com"


if __name__ == "__main__":
    pytest.main([__file__])
