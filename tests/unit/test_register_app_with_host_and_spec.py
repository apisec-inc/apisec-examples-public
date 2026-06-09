#!/usr/bin/env python3
"""Unit tests for register_app_with_host_and_spec.py script."""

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
from register_app_with_host_and_spec import (
    _json_dumps,
    main,
    parse_args,
)


class TestParseArgs:
    """Test argument parsing functionality."""

    def test_parse_args_with_required_parameters(self) -> None:
        """Test parsing with required parameters."""
        with patch("sys.argv", [
            "register_app_with_host_and_spec.py",
            "--app-name", "test-app",
            "--host-url", "https://api.example.com",
            "--spec-file", "spec.json"
        ]):
            args = parse_args()
            
            assert args.app_name == "test-app"
            assert args.host_url == "https://api.example.com"
            assert args.spec_file == "spec.json"
            assert args.spec_url is None
            assert args.instance_name == ""
            assert args.output_dir == ""
            assert args.verbose is False
            assert args.dry_run is False
            assert args.force is False

    def test_parse_args_with_spec_url(self) -> None:
        """Test parsing with spec URL instead of file."""
        with patch("sys.argv", [
            "register_app_with_host_and_spec.py",
            "--app-name", "test-app",
            "--host-url", "https://api.example.com",
            "--spec-url", "https://api.example.com/openapi.json"
        ]):
            args = parse_args()
            
            assert args.app_name == "test-app"
            assert args.host_url == "https://api.example.com"
            assert args.spec_file is None
            assert args.spec_url == "https://api.example.com/openapi.json"

    def test_parse_args_with_all_options(self) -> None:
        """Test parsing with all optional parameters."""
        with patch("sys.argv", [
            "register_app_with_host_and_spec.py",
            "--app-name", "test-app",
            "--host-url", "https://api.example.com",
            "--spec-file", "spec.json",
            "--instance-name", "test-instance",
            "--output-dir", "/tmp/output",
            "--verbose",
            "--dry-run",
            "--force"
        ]):
            args = parse_args()
            
            assert args.app_name == "test-app"
            assert args.host_url == "https://api.example.com"
            assert args.spec_file == "spec.json"
            assert args.instance_name == "test-instance"
            assert args.output_dir == "/tmp/output"
            assert args.verbose is True
            assert args.dry_run is True
            assert args.force is True

    def test_parse_args_missing_required_app_name(self) -> None:
        """Test parsing with missing required app-name."""
        with patch("sys.argv", [
            "register_app_with_host_and_spec.py",
            "--host-url", "https://api.example.com",
            "--spec-file", "spec.json"
        ]):
            with pytest.raises(SystemExit):
                parse_args()

    def test_parse_args_missing_required_host_url(self) -> None:
        """Test parsing with missing required host-url."""
        with patch("sys.argv", [
            "register_app_with_host_and_spec.py",
            "--app-name", "test-app",
            "--spec-file", "spec.json"
        ]):
            with pytest.raises(SystemExit):
                parse_args()

    def test_parse_args_missing_spec_source(self) -> None:
        """Test parsing with missing spec file or URL."""
        with patch("sys.argv", [
            "register_app_with_host_and_spec.py",
            "--app-name", "test-app",
            "--host-url", "https://api.example.com"
        ]):
            with pytest.raises(SystemExit):
                parse_args()

    def test_parse_args_both_spec_sources(self) -> None:
        """Test parsing with both spec file and URL (should fail)."""
        with patch("sys.argv", [
            "register_app_with_host_and_spec.py",
            "--app-name", "test-app",
            "--host-url", "https://api.example.com",
            "--spec-file", "spec.json",
            "--spec-url", "https://api.example.com/openapi.json"
        ]):
            with pytest.raises(SystemExit):
                parse_args()


class TestJsonDumps:
    """Test JSON serialization functionality."""

    def test_json_dumps_simple_dict(self) -> None:
        """Test JSON serialization of simple dictionary."""
        data = {"key": "value", "number": 123}
        result = _json_dumps(data)
        
        assert isinstance(result, str)
        parsed = json.loads(result)
        assert parsed == data

    def test_json_dumps_with_unicode(self) -> None:
        """Test JSON serialization with Unicode characters."""
        data = {"message": "Hello 世界", "emoji": "🚀"}
        result = _json_dumps(data)
        
        assert isinstance(result, str)
        parsed = json.loads(result)
        assert parsed == data

    def test_json_dumps_nested_structure(self) -> None:
        """Test JSON serialization of nested structure."""
        data = {
            "applicationId": "app-123",
            "instances": [
                {"instanceId": "inst-1", "hostUrl": "https://api1.example.com"},
                {"instanceId": "inst-2", "hostUrl": "https://api2.example.com"}
            ],
            "metadata": {
                "created": "2025-01-15T10:30:00Z",
                "tags": ["production", "api"]
            }
        }
        result = _json_dumps(data)
        
        assert isinstance(result, str)
        parsed = json.loads(result)
        assert parsed == data


class TestMainFunction:
    """Test main function functionality."""

    def test_main_dry_run_mode(self) -> None:
        """Test main function in dry run mode."""
        with patch("sys.argv", [
            "register_app_with_host_and_spec.py",
            "--app-name", "test-app",
            "--host-url", "https://api.example.com",
            "--spec-file", "spec.json",
            "--dry-run"
        ]):
            with patch("register_app_with_host_and_spec.load_config") as mock_load_config:
                mock_config = Mock()
                mock_config.apisec_output_dir = "output"
                mock_load_config.return_value = mock_config
                
                with patch("register_app_with_host_and_spec.ensure_output_dir") as mock_ensure_dir:
                    mock_ensure_dir.return_value = Path("output")
                    
                    with patch("register_app_with_host_and_spec.ok_json") as mock_ok_json:
                        main()
                        
                        mock_ok_json.assert_called_once()
                        call_args = mock_ok_json.call_args
                        assert call_args[0][0] == "register_app_with_host_and_spec"
                        assert call_args[0][1]["dry_run"] is True
                        assert call_args[0][1]["app_name"] == "test-app"
                        assert call_args[0][1]["host_url"] == "https://api.example.com"

    def test_main_with_spec_file_success(self) -> None:
        """Test main function with spec file success."""
        with patch("sys.argv", [
            "register_app_with_host_and_spec.py",
            "--app-name", "test-app",
            "--host-url", "https://api.example.com",
            "--spec-file", "spec.json"
        ]):
            with patch("register_app_with_host_and_spec.load_config") as mock_load_config:
                mock_config = Mock()
                mock_config.apisec_api_url = "https://api.apisecapps.com/v1"
                mock_config.apisec_api_token = "token123"
                mock_config.apisec_output_dir = "output"
                mock_load_config.return_value = mock_config
                
                with patch("register_app_with_host_and_spec.ensure_output_dir") as mock_ensure_dir:
                    mock_ensure_dir.return_value = Path("output")
                    
                    with patch("pathlib.Path.exists", return_value=True):
                        with patch("register_app_with_host_and_spec.curl_json_or_exit") as mock_curl:
                            # Mock app registration response
                            mock_curl.side_effect = [
                                {"applicationId": "app-123"},  # App registration
                                {"instances": [{"instanceId": "inst-123"}]}  # Instance creation
                            ]
                            
                            with patch("register_app_with_host_and_spec.write_receipt") as mock_write_receipt:
                                with patch("register_app_with_host_and_spec.ok_json") as mock_ok_json:
                                    main()
                                    
                                    # Verify app registration call
                                    assert mock_curl.call_count == 2
                                    
                                    # Verify receipt writing
                                    mock_write_receipt.assert_called_once()
                                    
                                    # Verify success output
                                    mock_ok_json.assert_called_once()

    def test_main_with_spec_url_success(self) -> None:
        """Test main function with spec URL success."""
        with patch("sys.argv", [
            "register_app_with_host_and_spec.py",
            "--app-name", "test-app",
            "--host-url", "https://api.example.com",
            "--spec-url", "https://api.example.com/openapi.json"
        ]):
            with patch("register_app_with_host_and_spec.load_config") as mock_load_config:
                mock_config = Mock()
                mock_config.apisec_api_url = "https://api.apisecapps.com/v1"
                mock_config.apisec_api_token = "token123"
                mock_config.apisec_output_dir = "output"
                mock_load_config.return_value = mock_config
                
                with patch("register_app_with_host_and_spec.ensure_output_dir") as mock_ensure_dir:
                    mock_ensure_dir.return_value = Path("output")
                    
                    with patch("register_app_with_host_and_spec.curl_json_or_exit") as mock_curl:
                        # Mock app registration response
                        mock_curl.side_effect = [
                            {"applicationId": "app-123"},  # App registration
                            {"instances": [{"instanceId": "inst-123"}]}  # Instance creation
                        ]
                        
                        with patch("register_app_with_host_and_spec.write_receipt") as mock_write_receipt:
                            with patch("register_app_with_host_and_spec.ok_json") as mock_ok_json:
                                main()
                                
                                # Verify app registration call
                                assert mock_curl.call_count == 2
                                
                                # Verify receipt writing
                                mock_write_receipt.assert_called_once()
                                
                                # Verify success output
                                mock_ok_json.assert_called_once()

    def test_main_spec_file_not_found(self) -> None:
        """Test main function with non-existent spec file."""
        with patch("sys.argv", [
            "register_app_with_host_and_spec.py",
            "--app-name", "test-app",
            "--host-url", "https://api.example.com",
            "--spec-file", "nonexistent.json"
        ]):
            with patch("register_app_with_host_and_spec.load_config") as mock_load_config:
                mock_config = Mock()
                mock_config.apisec_output_dir = "output"
                mock_load_config.return_value = mock_config
                
                with patch("register_app_with_host_and_spec.ensure_output_dir") as mock_ensure_dir:
                    mock_ensure_dir.return_value = Path("output")
                    
                    with patch("pathlib.Path.exists", return_value=False):
                        with patch("register_app_with_host_and_spec.err_json") as mock_err_json:
                            with pytest.raises(SystemExit):
                                main()
                            
                            mock_err_json.assert_called_once()
                            call_args = mock_err_json.call_args
                            assert call_args[0][0] == "register_app_with_host_and_spec"
                            assert call_args[1]["code"] == "spec_not_found"
                            assert call_args[1]["exit_code"] == 2

    def test_main_missing_application_id(self) -> None:
        """Test main function when app registration returns no applicationId."""
        with patch("sys.argv", [
            "register_app_with_host_and_spec.py",
            "--app-name", "test-app",
            "--host-url", "https://api.example.com",
            "--spec-file", "spec.json"
        ]):
            with patch("register_app_with_host_and_spec.load_config") as mock_load_config:
                mock_config = Mock()
                mock_config.apisec_api_url = "https://api.apisecapps.com/v1"
                mock_config.apisec_api_token = "token123"
                mock_config.apisec_output_dir = "output"
                mock_load_config.return_value = mock_config
                
                with patch("register_app_with_host_and_spec.ensure_output_dir") as mock_ensure_dir:
                    mock_ensure_dir.return_value = Path("output")
                    
                    with patch("pathlib.Path.exists", return_value=True):
                        with patch("register_app_with_host_and_spec.curl_json_or_exit") as mock_curl:
                            # Mock app registration response without applicationId
                            mock_curl.return_value = {"status": "success"}
                            
                            with patch("register_app_with_host_and_spec.err_json") as mock_err_json:
                                main()
                                
                                mock_err_json.assert_called_once()
                                call_args = mock_err_json.call_args
                                assert call_args[0][0] == "register_app_with_host_and_spec"
                                assert call_args[1]["code"] == "missing_application_id"
                                assert call_args[1]["exit_code"] == 1

    def test_main_with_instance_name(self) -> None:
        """Test main function with instance name."""
        with patch("sys.argv", [
            "register_app_with_host_and_spec.py",
            "--app-name", "test-app",
            "--host-url", "https://api.example.com",
            "--spec-file", "spec.json",
            "--instance-name", "test-instance"
        ]):
            with patch("register_app_with_host_and_spec.load_config") as mock_load_config:
                mock_config = Mock()
                mock_config.apisec_api_url = "https://api.apisecapps.com/v1"
                mock_config.apisec_api_token = "token123"
                mock_config.apisec_output_dir = "output"
                mock_load_config.return_value = mock_config
                
                with patch("register_app_with_host_and_spec.ensure_output_dir") as mock_ensure_dir:
                    mock_ensure_dir.return_value = Path("output")
                    
                    with patch("pathlib.Path.exists", return_value=True):
                        with patch("register_app_with_host_and_spec.curl_json_or_exit") as mock_curl:
                            # Mock app registration response
                            mock_curl.side_effect = [
                                {"applicationId": "app-123"},  # App registration
                                {"instances": [{"instanceId": "inst-123"}]}  # Instance creation
                            ]
                            
                            with patch("register_app_with_host_and_spec.write_receipt") as mock_write_receipt:
                                with patch("register_app_with_host_and_spec.ok_json") as mock_ok_json:
                                    main()
                                    
                                    # Verify receipt writing with instance name
                                    mock_write_receipt.assert_called_once()
                                    receipt_call = mock_write_receipt.call_args
                                    receipt_data = receipt_call[0][2]
                                    assert receipt_data["instanceName"] == "test-instance"

    def test_main_with_custom_output_dir(self) -> None:
        """Test main function with custom output directory."""
        with patch("sys.argv", [
            "register_app_with_host_and_spec.py",
            "--app-name", "test-app",
            "--host-url", "https://api.example.com",
            "--spec-file", "spec.json",
            "--output-dir", "/custom/output"
        ]):
            with patch("register_app_with_host_and_spec.load_config") as mock_load_config:
                mock_config = Mock()
                mock_config.apisec_api_url = "https://api.apisecapps.com/v1"
                mock_config.apisec_api_token = "token123"
                mock_config.apisec_output_dir = "output"
                mock_load_config.return_value = mock_config
                
                with patch("register_app_with_host_and_spec.ensure_output_dir") as mock_ensure_dir:
                    mock_ensure_dir.return_value = Path("/custom/output")
                    
                    with patch("pathlib.Path.exists", return_value=True):
                        with patch("register_app_with_host_and_spec.curl_json_or_exit") as mock_curl:
                            # Mock app registration response
                            mock_curl.side_effect = [
                                {"applicationId": "app-123"},  # App registration
                                {"instances": [{"instanceId": "inst-123"}]}  # Instance creation
                            ]
                            
                            with patch("register_app_with_host_and_spec.write_receipt") as mock_write_receipt:
                                with patch("register_app_with_host_and_spec.ok_json") as mock_ok_json:
                                    main()
                                    
                                    # Verify output directory is used
                                    mock_ensure_dir.assert_called_once_with("/custom/output", force=False)
                                    mock_write_receipt.assert_called_once()


class TestCurlArgsConstruction:
    """Test curl arguments construction functionality."""

    def test_curl_args_with_spec_file(self) -> None:
        """Test curl arguments construction with spec file."""
        with patch("sys.argv", [
            "register_app_with_host_and_spec.py",
            "--app-name", "test-app",
            "--host-url", "https://api.example.com",
            "--spec-file", "spec.json"
        ]):
            with patch("register_app_with_host_and_spec.load_config") as mock_load_config:
                mock_config = Mock()
                mock_config.apisec_api_url = "https://api.apisecapps.com/v1"
                mock_config.apisec_api_token = "token123"
                mock_config.apisec_output_dir = "output"
                mock_load_config.return_value = mock_config
                
                with patch("register_app_with_host_and_spec.ensure_output_dir") as mock_ensure_dir:
                    mock_ensure_dir.return_value = Path("output")
                    
                    with patch("pathlib.Path.exists", return_value=True):
                        with patch("register_app_with_host_and_spec.curl_json_or_exit") as mock_curl:
                            mock_curl.side_effect = [
                                {"applicationId": "app-123"},
                                {"instances": [{"instanceId": "inst-123"}]}
                            ]
                            
                            with patch("register_app_with_host_and_spec.write_receipt"):
                                with patch("register_app_with_host_and_spec.ok_json"):
                                    main()
                                    
                                    # Verify curl args for app registration
                                    app_reg_call = mock_curl.call_args_list[0]
                                    curl_args = app_reg_call[0][1]
                                    
                                    assert "-F" in curl_args
                                    assert "fileUpload=@spec.json;type=application/json" in curl_args
                                    assert "applicationName=test-app" in curl_args
                                    assert "origin=TENANT_PORTAL" in curl_args
                                    assert "oasUrl=" in curl_args

    def test_curl_args_with_spec_url(self) -> None:
        """Test curl arguments construction with spec URL."""
        with patch("sys.argv", [
            "register_app_with_host_and_spec.py",
            "--app-name", "test-app",
            "--host-url", "https://api.example.com",
            "--spec-url", "https://api.example.com/openapi.json"
        ]):
            with patch("register_app_with_host_and_spec.load_config") as mock_load_config:
                mock_config = Mock()
                mock_config.apisec_api_url = "https://api.apisecapps.com/v1"
                mock_config.apisec_api_token = "token123"
                mock_config.apisec_output_dir = "output"
                mock_load_config.return_value = mock_config
                
                with patch("register_app_with_host_and_spec.ensure_output_dir") as mock_ensure_dir:
                    mock_ensure_dir.return_value = Path("output")
                    
                    with patch("register_app_with_host_and_spec.curl_json_or_exit") as mock_curl:
                        mock_curl.side_effect = [
                            {"applicationId": "app-123"},
                            {"instances": [{"instanceId": "inst-123"}]}
                        ]
                        
                        with patch("register_app_with_host_and_spec.write_receipt"):
                            with patch("register_app_with_host_and_spec.ok_json"):
                                main()
                                
                                # Verify curl args for app registration
                                app_reg_call = mock_curl.call_args_list[0]
                                curl_args = app_reg_call[0][1]
                                
                                assert "-F" in curl_args
                                assert "fileUpload=" in curl_args
                                assert "applicationName=test-app" in curl_args
                                assert "origin=TENANT_PORTAL" in curl_args
                                assert "oasUrl=https://api.example.com/openapi.json" in curl_args

    def test_curl_args_for_instance_creation(self) -> None:
        """Test curl arguments construction for instance creation."""
        with patch("sys.argv", [
            "register_app_with_host_and_spec.py",
            "--app-name", "test-app",
            "--host-url", "https://api.example.com",
            "--spec-file", "spec.json"
        ]):
            with patch("register_app_with_host_and_spec.load_config") as mock_load_config:
                mock_config = Mock()
                mock_config.apisec_api_url = "https://api.apisecapps.com/v1"
                mock_config.apisec_api_token = "token123"
                mock_config.apisec_output_dir = "output"
                mock_load_config.return_value = mock_config
                
                with patch("register_app_with_host_and_spec.ensure_output_dir") as mock_ensure_dir:
                    mock_ensure_dir.return_value = Path("output")
                    
                    with patch("pathlib.Path.exists", return_value=True):
                        with patch("register_app_with_host_and_spec.curl_json_or_exit") as mock_curl:
                            mock_curl.side_effect = [
                                {"applicationId": "app-123"},
                                {"instances": [{"instanceId": "inst-123"}]}
                            ]
                            
                            with patch("register_app_with_host_and_spec.write_receipt"):
                                with patch("register_app_with_host_and_spec.ok_json"):
                                    main()
                                    
                                    # Verify curl args for instance creation
                                    instance_call = mock_curl.call_args_list[1]
                                    curl_args = instance_call[0][1]
                                    
                                    assert "-X" in curl_args
                                    assert "POST" in curl_args
                                    assert "Content-Type: application/json" in curl_args
                                    assert "-d" in curl_args
                                    
                                    # Check payload
                                    payload_arg = curl_args[curl_args.index("-d") + 1]
                                    payload = json.loads(payload_arg)
                                    assert "instanceRequestItems" in payload
                                    assert len(payload["instanceRequestItems"]) == 1
                                    assert payload["instanceRequestItems"][0]["hostUrl"] == "https://api.example.com"


class TestReceiptGeneration:
    """Test receipt generation functionality."""

    def test_receipt_structure(self) -> None:
        """Test receipt structure and content."""
        with patch("sys.argv", [
            "register_app_with_host_and_spec.py",
            "--app-name", "test-app",
            "--host-url", "https://api.example.com",
            "--spec-file", "spec.json",
            "--instance-name", "test-instance"
        ]):
            with patch("register_app_with_host_and_spec.load_config") as mock_load_config:
                mock_config = Mock()
                mock_config.apisec_api_url = "https://api.apisecapps.com/v1"
                mock_config.apisec_api_token = "token123"
                mock_config.apisec_output_dir = "output"
                mock_load_config.return_value = mock_config
                
                with patch("register_app_with_host_and_spec.ensure_output_dir") as mock_ensure_dir:
                    mock_ensure_dir.return_value = Path("output")
                    
                    with patch("pathlib.Path.exists", return_value=True):
                        with patch("register_app_with_host_and_spec.curl_json_or_exit") as mock_curl:
                            mock_curl.side_effect = [
                                {"applicationId": "app-123"},
                                {"instances": [{"instanceId": "inst-123"}]}
                            ]
                            
                            with patch("register_app_with_host_and_spec.write_receipt") as mock_write_receipt:
                                with patch("register_app_with_host_and_spec.ok_json") as mock_ok_json:
                                    main()
                                    
                                    # Verify receipt structure
                                    mock_write_receipt.assert_called_once()
                                    receipt_call = mock_write_receipt.call_args
                                    receipt_data = receipt_call[0][2]
                                    
                                    assert receipt_data["applicationId"] == "app-123"
                                    assert receipt_data["applicationName"] == "test-app"
                                    assert receipt_data["instanceIds"] == ["inst-123"]
                                    assert receipt_data["hostUrl"] == "https://api.example.com"
                                    assert receipt_data["instanceName"] == "test-instance"

    def test_receipt_without_instance_name(self) -> None:
        """Test receipt without instance name."""
        with patch("sys.argv", [
            "register_app_with_host_and_spec.py",
            "--app-name", "test-app",
            "--host-url", "https://api.example.com",
            "--spec-file", "spec.json"
        ]):
            with patch("register_app_with_host_and_spec.load_config") as mock_load_config:
                mock_config = Mock()
                mock_config.apisec_api_url = "https://api.apisecapps.com/v1"
                mock_config.apisec_api_token = "token123"
                mock_config.apisec_output_dir = "output"
                mock_load_config.return_value = mock_config
                
                with patch("register_app_with_host_and_spec.ensure_output_dir") as mock_ensure_dir:
                    mock_ensure_dir.return_value = Path("output")
                    
                    with patch("pathlib.Path.exists", return_value=True):
                        with patch("register_app_with_host_and_spec.curl_json_or_exit") as mock_curl:
                            mock_curl.side_effect = [
                                {"applicationId": "app-123"},
                                {"instances": [{"instanceId": "inst-123"}]}
                            ]
                            
                            with patch("register_app_with_host_and_spec.write_receipt") as mock_write_receipt:
                                with patch("register_app_with_host_and_spec.ok_json") as mock_ok_json:
                                    main()
                                    
                                    # Verify receipt without instance name
                                    receipt_call = mock_write_receipt.call_args
                                    receipt_data = receipt_call[0][2]
                                    
                                    assert receipt_data["instanceName"] is None

    def test_receipt_with_multiple_instances(self) -> None:
        """Test receipt with multiple instances."""
        with patch("sys.argv", [
            "register_app_with_host_and_spec.py",
            "--app-name", "test-app",
            "--host-url", "https://api.example.com",
            "--spec-file", "spec.json"
        ]):
            with patch("register_app_with_host_and_spec.load_config") as mock_load_config:
                mock_config = Mock()
                mock_config.apisec_api_url = "https://api.apisecapps.com/v1"
                mock_config.apisec_api_token = "token123"
                mock_config.apisec_output_dir = "output"
                mock_load_config.return_value = mock_config
                
                with patch("register_app_with_host_and_spec.ensure_output_dir") as mock_ensure_dir:
                    mock_ensure_dir.return_value = Path("output")
                    
                    with patch("pathlib.Path.exists", return_value=True):
                        with patch("register_app_with_host_and_spec.curl_json_or_exit") as mock_curl:
                            mock_curl.side_effect = [
                                {"applicationId": "app-123"},
                                {"instances": [
                                    {"instanceId": "inst-123"},
                                    {"instanceId": "inst-456"}
                                ]}
                            ]
                            
                            with patch("register_app_with_host_and_spec.write_receipt") as mock_write_receipt:
                                with patch("register_app_with_host_and_spec.ok_json") as mock_ok_json:
                                    main()
                                    
                                    # Verify receipt with multiple instances
                                    receipt_call = mock_write_receipt.call_args
                                    receipt_data = receipt_call[0][2]
                                    
                                    assert len(receipt_data["instanceIds"]) == 2
                                    assert "inst-123" in receipt_data["instanceIds"]
                                    assert "inst-456" in receipt_data["instanceIds"]


if __name__ == "__main__":
    pytest.main([__file__])
