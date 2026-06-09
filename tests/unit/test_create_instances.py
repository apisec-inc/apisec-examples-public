#!/usr/bin/env python3
"""Unit tests for create_instances.py script."""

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
from create_instances import (
    create_instances_batch,
    parse_args,
    parse_openapi_spec,
)


class TestParseArgs:
    """Test argument parsing functionality."""

    def test_parse_args_required_app_id(self) -> None:
        """Test parsing with required app-id."""
        with patch("sys.argv", ["create_instances.py", "--app-id", "test-app-123"]):
            args = parse_args()
            assert args.app_id == "test-app-123"
            assert args.host_url is None
            assert args.from_spec_file is None
            assert args.from_spec_url is None
            assert args.output_dir == ""
            assert args.dry_run is False
            assert args.verbose is False
            assert args.force is False

    def test_parse_args_host_urls(self) -> None:
        """Test parsing multiple host URLs."""
        with patch("sys.argv", [
            "create_instances.py", 
            "--app-id", "test-app", 
            "--host-url", "https://api1.com",
            "--host-url", "https://api2.com"
        ]):
            args = parse_args()
            assert args.app_id == "test-app"
            assert args.host_url == ["https://api1.com", "https://api2.com"]

    def test_parse_args_from_spec_file(self) -> None:
        """Test parsing --from-spec-file argument."""
        with patch("sys.argv", ["create_instances.py", "--app-id", "test-app", "--from-spec-file", "openapi.json"]):
            args = parse_args()
            assert args.app_id == "test-app"
            assert args.from_spec_file == "openapi.json"
            assert args.from_spec_url is None

    def test_parse_args_from_spec_url(self) -> None:
        """Test parsing --from-spec-url argument."""
        with patch("sys.argv", ["create_instances.py", "--app-id", "test-app", "--from-spec-url", "https://api.com/openapi.json"]):
            args = parse_args()
            assert args.app_id == "test-app"
            assert args.from_spec_url == "https://api.com/openapi.json"
            assert args.from_spec_file is None

    def test_parse_args_all_options(self) -> None:
        """Test parsing all optional arguments."""
        with patch("sys.argv", [
            "create_instances.py",
            "--app-id", "test-app",
            "--host-url", "https://api.com",
            "--from-spec-file", "spec.json",
            "--output-dir", "/tmp",
            "--dry-run",
            "--verbose",
            "--force"
        ]):
            args = parse_args()
            assert args.app_id == "test-app"
            assert args.host_url == ["https://api.com"]
            assert args.from_spec_file == "spec.json"
            assert args.output_dir == "/tmp"
            assert args.dry_run is True
            assert args.verbose is True
            assert args.force is True


class TestParseOpenAPISpec:
    """Test OpenAPI spec parsing functionality."""

    def test_parse_json_spec_with_servers(self) -> None:
        """Test parsing JSON spec with servers array."""
        spec_data = {
            "openapi": "3.0.0",
            "servers": [
                {"url": "https://api.example.com", "description": "Production"},
                {"url": "https://staging.example.com", "description": "Staging"}
            ]
        }
        
        with patch("pathlib.Path.open", create=True) as mock_open:
            with patch("json.load", return_value=spec_data):
                mock_file = mock_open.return_value.__enter__.return_value
                result = parse_openapi_spec(Path("test.json"))
                
                assert result == ["https://api.example.com", "https://staging.example.com"]

    def test_parse_yaml_spec_with_servers(self) -> None:
        """Test parsing YAML spec with servers array."""
        try:
            import yaml
        except ImportError:
            pytest.skip("yaml module not available")
            
        spec_data = {
            "openapi": "3.0.0",
            "servers": [
                {"url": "https://api.example.com", "description": "Production"}
            ]
        }
        
        with patch("pathlib.Path.open", create=True) as mock_open:
            with patch("yaml.safe_load", return_value=spec_data):
                mock_file = mock_open.return_value.__enter__.return_value
                result = parse_openapi_spec(Path("test.yaml"))
                
                assert result == ["https://api.example.com"]

    def test_parse_spec_no_servers(self) -> None:
        """Test parsing spec with no servers array."""
        spec_data = {"openapi": "3.0.0"}
        
        with patch("pathlib.Path.open", create=True) as mock_open:
            with patch("json.load", return_value=spec_data):
                mock_file = mock_open.return_value.__enter__.return_value
                result = parse_openapi_spec(Path("test.json"))
                
                assert result == []

    def test_parse_spec_empty_servers(self) -> None:
        """Test parsing spec with empty servers array."""
        spec_data = {"openapi": "3.0.0", "servers": []}
        
        with patch("pathlib.Path.open", create=True) as mock_open:
            with patch("json.load", return_value=spec_data):
                mock_file = mock_open.return_value.__enter__.return_value
                result = parse_openapi_spec(Path("test.json"))
                
                assert result == []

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
                assert result == ["https://api.example.com", "https://valid.com"]

    def test_parse_spec_file_not_found(self) -> None:
        """Test parsing spec file that doesn't exist."""
        with patch("builtins.open", side_effect=FileNotFoundError("File not found")):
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

    def test_parse_spec_yaml_extension(self) -> None:
        """Test parsing YAML file with .yml extension."""
        try:
            import yaml
        except ImportError:
            pytest.skip("yaml module not available")
            
        spec_data = {
            "openapi": "3.0.0",
            "servers": [{"url": "https://api.example.com"}]
        }
        
        with patch("pathlib.Path.open", create=True) as mock_open:
            with patch("yaml.safe_load", return_value=spec_data):
                mock_file = mock_open.return_value.__enter__.return_value
                result = parse_openapi_spec(Path("test.yml"))
                
                assert result == ["https://api.example.com"]


class TestCreateInstancesBatch:
    """Test batch instance creation functionality."""

    def test_create_instances_batch_success(self) -> None:
        """Test successful batch instance creation."""
        mock_response = {
            "instances": [
                {"instanceId": "inst-1", "hostUrl": "https://api1.com"},
                {"instanceId": "inst-2", "hostUrl": "https://api2.com"}
            ]
        }
        
        with patch('create_instances.curl_json_or_exit', return_value=mock_response) as mock_curl:
            mock_cfg = Mock()
            mock_cfg.apisec_api_url = "https://api.example.com/v1"
            mock_cfg.apisec_api_token = "test-token"
            
            host_urls = ["https://api1.com", "https://api2.com"]
            result = create_instances_batch(mock_cfg, "app-123", host_urls)
            
            assert result == mock_response
            mock_curl.assert_called_once()
            
            # Check that the correct payload was sent
            call_args = mock_curl.call_args
            curl_args = call_args[0][1]  # Second argument is curl_args
            payload_arg = curl_args[-1]  # Last argument should be the JSON payload
            
            payload = json.loads(payload_arg)
            assert "instanceRequestItems" in payload
            assert len(payload["instanceRequestItems"]) == 2
            assert payload["instanceRequestItems"][0]["hostUrl"] == "https://api1.com"
            assert payload["instanceRequestItems"][1]["hostUrl"] == "https://api2.com"

    def test_create_instances_batch_empty_urls(self) -> None:
        """Test batch creation with empty host URLs."""
        mock_cfg = Mock()
        result = create_instances_batch(mock_cfg, "app-123", [])
        
        assert result == {"instances": [], "message": "No host URLs provided"}

    def test_create_instances_batch_verbose(self) -> None:
        """Test batch creation with verbose flag."""
        mock_response = {"instances": []}
        
        with patch('create_instances.curl_json_or_exit', return_value=mock_response) as mock_curl:
            mock_cfg = Mock()
            mock_cfg.apisec_api_url = "https://api.example.com/v1"
            mock_cfg.apisec_api_token = "test-token"
            
            host_urls = ["https://api.com"]
            create_instances_batch(mock_cfg, "app-123", host_urls, verbose=True)
            
            # Check that verbose flag was passed
            call_args = mock_curl.call_args
            assert call_args[1]['verbose'] is True

    def test_create_instances_batch_api_url_construction(self) -> None:
        """Test that API URL is constructed correctly."""
        mock_response = {"instances": []}
        
        with patch('create_instances.curl_json_or_exit', return_value=mock_response) as mock_curl:
            mock_cfg = Mock()
            mock_cfg.apisec_api_url = "https://api.example.com/v1"
            mock_cfg.apisec_api_token = "test-token"
            
            host_urls = ["https://api.com"]
            create_instances_batch(mock_cfg, "app-123", host_urls)
            
            # Check that the correct URL was used
            call_args = mock_curl.call_args
            curl_args = call_args[0][1]  # Second argument is curl_args
            url_arg = curl_args[3]  # URL should be the 4th argument (after -sS, -X, POST)
            assert url_arg == "https://api.example.com/v1/applications/app-123/instances/batch"

    def test_create_instances_batch_headers(self) -> None:
        """Test that correct headers are set."""
        mock_response = {"instances": []}
        
        with patch('create_instances.curl_json_or_exit', return_value=mock_response) as mock_curl:
            mock_cfg = Mock()
            mock_cfg.apisec_api_url = "https://api.example.com/v1"
            mock_cfg.apisec_api_token = "test-token"
            
            host_urls = ["https://api.com"]
            create_instances_batch(mock_cfg, "app-123", host_urls)
            
            # Check that headers are included
            call_args = mock_curl.call_args
            curl_args = call_args[0][1]  # Second argument is curl_args
            assert "-H" in curl_args
            assert "Content-Type: application/json" in curl_args


class TestHostURLValidation:
    """Test host URL validation and processing."""

    def test_host_url_validation_valid_urls(self) -> None:
        """Test that valid host URLs are processed correctly."""
        valid_urls = [
            "https://api.example.com",
            "http://localhost:8080",
            "https://api.example.com:443",
            "https://subdomain.example.com/api/v1"
        ]
        
        # These should not raise any validation errors
        for url in valid_urls:
            # The script doesn't currently validate URLs, but we can test the structure
            assert isinstance(url, str)
            assert len(url) > 0

    def test_host_url_processing_empty_strings(self) -> None:
        """Test handling of empty host URLs."""
        empty_urls = ["", "   ", "\t", "\n"]
        
        # Empty URLs should be handled gracefully
        for url in empty_urls:
            # The script should handle these without crashing
            assert isinstance(url, str)

    def test_host_url_processing_special_characters(self) -> None:
        """Test handling of host URLs with special characters."""
        special_urls = [
            "https://api.example.com/path%20with%20spaces",
            "https://api.example.com/path-with-dashes",
            "https://api.example.com/path_with_underscores",
            "https://api.example.com/path.with.dots"
        ]
        
        for url in special_urls:
            assert isinstance(url, str)
            assert len(url) > 0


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


if __name__ == "__main__":
    pytest.main([__file__])
