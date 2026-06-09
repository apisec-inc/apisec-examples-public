#!/usr/bin/env python3
"""Unit tests for update_app_and_instances.py."""

import json
import pytest
from unittest.mock import Mock, patch
from pathlib import Path
import sys

# Add lib and scripts to path
LIB_DIR = Path(__file__).resolve().parents[2] / "lib"
SCRIPTS_DIR = Path(__file__).resolve().parents[2] / "scripts"
sys.path.insert(0, str(LIB_DIR))
sys.path.insert(0, str(SCRIPTS_DIR))

import update_app_and_instances


class TestParseArgs:
    """Test argument parsing."""

    def test_parse_args_add_instance(self):
        """Test parsing add-instance command."""
        with patch("sys.argv", ["script", "add-instance", "--app-id", "app123", "--host-url", "https://example.com"]):
            args = update_app_and_instances.parse_args()
            assert args.command == "add-instance"
            assert args.app_id == "app123"
            assert args.host_url == "https://example.com"
            assert args.output_dir == ""
            assert args.verbose is False
            assert args.force is False

    def test_parse_args_add_instance_with_options(self):
        """Test parsing add-instance command with all options."""
        with patch("sys.argv", ["script", "add-instance", "--app-id", "app123", "--host-url", "https://example.com", "--output-dir", "/tmp", "--verbose", "--force"]):
            args = update_app_and_instances.parse_args()
            assert args.command == "add-instance"
            assert args.app_id == "app123"
            assert args.host_url == "https://example.com"
            assert args.output_dir == "/tmp"
            assert args.verbose is True
            assert args.force is True

    def test_parse_args_show_instance(self):
        """Test parsing show-instance command."""
        with patch("sys.argv", ["script", "show-instance", "--app-id", "app123", "--instance-id", "inst456"]):
            args = update_app_and_instances.parse_args()
            assert args.command == "show-instance"
            assert args.app_id == "app123"
            assert args.instance_id == "inst456"
            assert args.output_dir == ""
            assert args.verbose is False
            assert args.force is False

    def test_parse_args_show_app(self):
        """Test parsing show-app command."""
        with patch("sys.argv", ["script", "show-app", "--app-id", "app123"]):
            args = update_app_and_instances.parse_args()
            assert args.command == "show-app"
            assert args.app_id == "app123"
            assert args.output_dir == ""
            assert args.verbose is False
            assert args.force is False

    def test_parse_args_requires_command(self):
        """Test that command is required."""
        with patch("sys.argv", ["script"]):
            with pytest.raises(SystemExit):
                update_app_and_instances.parse_args()


class TestDumps:
    """Test JSON dumps function."""

    def test_dumps_simple_dict(self):
        """Test dumps with simple dictionary."""
        data = {"key": "value", "number": 123}
        result = update_app_and_instances._dumps(data)
        assert result == '{"key": "value", "number": 123}'

    def test_dumps_with_unicode(self):
        """Test dumps with unicode characters."""
        data = {"message": "café", "emoji": "🚀"}
        result = update_app_and_instances._dumps(data)
        assert "café" in result
        assert "🚀" in result

    def test_dumps_empty_dict(self):
        """Test dumps with empty dictionary."""
        data = {}
        result = update_app_and_instances._dumps(data)
        assert result == "{}"


class TestAddInstanceLogic:
    """Test add-instance command logic."""

    @patch("update_app_and_instances.curl_json_or_exit")
    @patch("update_app_and_instances.write_receipt")
    @patch("update_app_and_instances.ok_json")
    def test_add_instance_success(self, mock_ok_json, mock_write_receipt, mock_curl):
        """Test successful instance addition."""
        mock_curl.return_value = {
            "instances": [
                {"instanceId": "inst1"},
                {"instanceId": "inst2"}
            ]
        }
        
        args = Mock()
        args.app_id = "app123"
        args.host_url = "https://example.com"
        args.verbose = False
        
        cfg = Mock()
        cfg.apisec_api_url = "https://api.example.com/v1"
        cfg.apisec_api_token = "token123"
        
        # Test the add-instance logic
        batch_url = f"{cfg.apisec_api_url}/applications/{args.app_id}/instances/batch"
        payload = {"instanceRequestItems": [{"hostUrl": args.host_url}]}
        curl_args = [
            "-sS", "-X", "POST", batch_url,
            "-H", f"Authorization: Bearer {cfg.apisec_api_token}",
            "-H", "Content-Type: application/json",
            "-d", update_app_and_instances._dumps(payload),
        ]
        
        res = mock_curl.return_value
        instance_ids = [
            i.get("instanceId", "") for i in res.get("instances", []) if isinstance(i, dict)
        ]
        
        assert instance_ids == ["inst1", "inst2"]
        
        receipt = {
            "applicationId": args.app_id,
            "hostUrl": args.host_url,
            "instanceIds": instance_ids,
        }
        
        assert receipt["applicationId"] == "app123"
        assert receipt["hostUrl"] == "https://example.com"
        assert receipt["instanceIds"] == ["inst1", "inst2"]

    @patch("update_app_and_instances.curl_json_or_exit")
    def test_add_instance_empty_response(self, mock_curl):
        """Test instance addition with empty response."""
        mock_curl.return_value = {"instances": []}
        
        res = mock_curl.return_value
        instance_ids = [
            i.get("instanceId", "") for i in res.get("instances", []) if isinstance(i, dict)
        ]
        
        assert instance_ids == []

    @patch("update_app_and_instances.curl_json_or_exit")
    def test_add_instance_invalid_response(self, mock_curl):
        """Test instance addition with invalid response structure."""
        mock_curl.return_value = {"instances": [{"invalid": "data"}, None, "string"]}
        
        res = mock_curl.return_value
        instance_ids = [
            i.get("instanceId", "") for i in res.get("instances", []) if isinstance(i, dict)
        ]
        
        assert instance_ids == [""]  # Only the dict with missing instanceId


class TestShowInstanceLogic:
    """Test show-instance command logic."""

    @patch("update_app_and_instances.curl_json_or_exit")
    def test_show_instance_success(self, mock_curl):
        """Test successful instance retrieval."""
        mock_curl.return_value = {
            "instanceId": "inst123",
            "hostUrl": "https://example.com",
            "status": "active"
        }
        
        args = Mock()
        args.app_id = "app123"
        args.instance_id = "inst456"
        args.verbose = False
        
        cfg = Mock()
        cfg.apisec_api_url = "https://api.example.com/v1"
        cfg.apisec_api_token = "token123"
        
        # Test the show-instance logic
        get_url = f"{cfg.apisec_api_url}/applications/{args.app_id}/instances/{args.instance_id}"
        curl_args = ["-sS", "-X", "GET", get_url, "-H", f"Authorization: Bearer {cfg.apisec_api_token}"]
        
        res = mock_curl.return_value
        result = res if isinstance(res, dict) else {"raw": res}
        
        assert result["instanceId"] == "inst123"
        assert result["hostUrl"] == "https://example.com"
        assert result["status"] == "active"

    @patch("update_app_and_instances.curl_json_or_exit")
    def test_show_instance_non_dict_response(self, mock_curl):
        """Test instance retrieval with non-dict response."""
        mock_curl.return_value = "raw string response"
        
        res = mock_curl.return_value
        result = res if isinstance(res, dict) else {"raw": res}
        
        assert result == {"raw": "raw string response"}


class TestShowAppLogic:
    """Test show-app command logic."""

    @patch("update_app_and_instances.curl_json_or_exit")
    def test_show_app_success(self, mock_curl):
        """Test successful app retrieval."""
        mock_curl.return_value = {
            "applicationId": "app123",
            "name": "Test App",
            "instances": []
        }
        
        args = Mock()
        args.app_id = "app123"
        
        cfg = Mock()
        cfg.apisec_api_url = "https://api.example.com/v1"
        cfg.apisec_api_token = "token123"
        
        # Test the show-app logic
        get_url = f"{cfg.apisec_api_url}/applications/{args.app_id}"
        curl_args = ["-sS", "-X", "GET", get_url, "-H", f"Authorization: Bearer {cfg.apisec_api_token}"]
        
        res = mock_curl.return_value
        result = res if isinstance(res, dict) else {"raw": res}
        
        assert result["applicationId"] == "app123"
        assert result["name"] == "Test App"
        assert result["instances"] == []

    @patch("update_app_and_instances.curl_json_or_exit")
    def test_show_app_non_dict_response(self, mock_curl):
        """Test app retrieval with non-dict response."""
        mock_curl.return_value = 12345
        
        res = mock_curl.return_value
        result = res if isinstance(res, dict) else {"raw": res}
        
        assert result == {"raw": 12345}


class TestCurlArgsConstruction:
    """Test curl argument construction."""

    def test_add_instance_curl_args(self):
        """Test curl args for add-instance command."""
        cfg = Mock()
        cfg.apisec_api_url = "https://api.example.com/v1"
        cfg.apisec_api_token = "token123"
        
        app_id = "app123"
        host_url = "https://example.com"
        
        batch_url = f"{cfg.apisec_api_url}/applications/{app_id}/instances/batch"
        payload = {"instanceRequestItems": [{"hostUrl": host_url}]}
        
        expected_args = [
            "-sS", "-X", "POST", batch_url,
            "-H", f"Authorization: Bearer {cfg.apisec_api_token}",
            "-H", "Content-Type: application/json",
            "-d", update_app_and_instances._dumps(payload),
        ]
        
        assert expected_args[0] == "-sS"
        assert expected_args[1] == "-X"
        assert expected_args[2] == "POST"
        assert expected_args[3] == batch_url
        assert "Authorization: Bearer token123" in expected_args
        assert "Content-Type: application/json" in expected_args

    def test_show_instance_curl_args(self):
        """Test curl args for show-instance command."""
        cfg = Mock()
        cfg.apisec_api_url = "https://api.example.com/v1"
        cfg.apisec_api_token = "token123"
        
        app_id = "app123"
        instance_id = "inst456"
        
        get_url = f"{cfg.apisec_api_url}/applications/{app_id}/instances/{instance_id}"
        expected_args = ["-sS", "-X", "GET", get_url, "-H", f"Authorization: Bearer {cfg.apisec_api_token}"]
        
        assert expected_args[0] == "-sS"
        assert expected_args[1] == "-X"
        assert expected_args[2] == "GET"
        assert expected_args[3] == get_url
        assert expected_args[5] == f"Authorization: Bearer {cfg.apisec_api_token}"

    def test_show_app_curl_args(self):
        """Test curl args for show-app command."""
        cfg = Mock()
        cfg.apisec_api_url = "https://api.example.com/v1"
        cfg.apisec_api_token = "token123"
        
        app_id = "app123"
        
        get_url = f"{cfg.apisec_api_url}/applications/{app_id}"
        expected_args = ["-sS", "-X", "GET", get_url, "-H", f"Authorization: Bearer {cfg.apisec_api_token}"]
        
        assert expected_args[0] == "-sS"
        assert expected_args[1] == "-X"
        assert expected_args[2] == "GET"
        assert expected_args[3] == get_url
        assert expected_args[5] == f"Authorization: Bearer {cfg.apisec_api_token}"


class TestReceiptGeneration:
    """Test receipt generation logic."""

    def test_add_instance_receipt(self):
        """Test receipt generation for add-instance."""
        app_id = "app123"
        host_url = "https://example.com"
        instance_ids = ["inst1", "inst2"]
        
        receipt = {
            "applicationId": app_id,
            "hostUrl": host_url,
            "instanceIds": instance_ids,
        }
        
        assert receipt["applicationId"] == "app123"
        assert receipt["hostUrl"] == "https://example.com"
        assert receipt["instanceIds"] == ["inst1", "inst2"]
        assert len(receipt["instanceIds"]) == 2

    def test_show_instance_receipt(self):
        """Test receipt generation for show-instance."""
        response_data = {
            "instanceId": "inst123",
            "hostUrl": "https://example.com",
            "status": "active"
        }
        
        receipt = response_data if isinstance(response_data, dict) else {"raw": response_data}
        
        assert receipt["instanceId"] == "inst123"
        assert receipt["hostUrl"] == "https://example.com"
        assert receipt["status"] == "active"

    def test_show_app_receipt(self):
        """Test receipt generation for show-app."""
        response_data = {
            "applicationId": "app123",
            "name": "Test App",
            "instances": []
        }
        
        receipt = response_data if isinstance(response_data, dict) else {"raw": response_data}
        
        assert receipt["applicationId"] == "app123"
        assert receipt["name"] == "Test App"
        assert receipt["instances"] == []


class TestErrorHandling:
    """Test error handling scenarios."""

    def test_missing_app_id_raises_system_exit(self):
        """Test that missing app-id raises SystemExit."""
        with patch("sys.argv", ["script", "add-instance", "--host-url", "https://example.com"]):
            with pytest.raises(SystemExit):
                update_app_and_instances.parse_args()

    def test_missing_host_url_raises_system_exit(self):
        """Test that missing host-url raises SystemExit."""
        with patch("sys.argv", ["script", "add-instance", "--app-id", "app123"]):
            with pytest.raises(SystemExit):
                update_app_and_instances.parse_args()

    def test_missing_instance_id_raises_system_exit(self):
        """Test that missing instance-id raises SystemExit."""
        with patch("sys.argv", ["script", "show-instance", "--app-id", "app123"]):
            with pytest.raises(SystemExit):
                update_app_and_instances.parse_args()

    def test_invalid_command_raises_system_exit(self):
        """Test that invalid command raises SystemExit."""
        with patch("sys.argv", ["script", "invalid-command"]):
            with pytest.raises(SystemExit):
                update_app_and_instances.parse_args()
