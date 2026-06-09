#!/usr/bin/env python3
"""Unit tests for list_instances.py script."""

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
from list_instances import (
    format_instance_table,
    get_all_applications,
    get_application_details,
    parse_args,
)


class TestParseArgs:
    """Test argument parsing functionality."""

    def test_parse_args_all_flag(self) -> None:
        """Test parsing --all flag."""
        with patch("sys.argv", ["list_instances.py", "--all"]):
            args = parse_args()
            assert args.all is True
            assert args.app_id is None
            assert args.format == "json"
            assert args.output_dir == ""
            assert args.verbose is False
            assert args.force is False

    def test_parse_args_app_id(self) -> None:
        """Test parsing --app-id argument."""
        with patch("sys.argv", ["list_instances.py", "--app-id", "test-app-123"]):
            args = parse_args()
            assert args.all is False
            assert args.app_id == "test-app-123"
            assert args.format == "json"
            assert args.output_dir == ""
            assert args.verbose is False
            assert args.force is False

    def test_parse_args_table_format(self) -> None:
        """Test parsing --format table argument."""
        with patch("sys.argv", ["list_instances.py", "--app-id", "test-app", "--format", "table"]):
            args = parse_args()
            assert args.format == "table"

    def test_parse_args_verbose_force(self) -> None:
        """Test parsing --verbose and --force flags."""
        with patch("sys.argv", ["list_instances.py", "--all", "--verbose", "--force"]):
            args = parse_args()
            assert args.verbose is True
            assert args.force is True

    def test_parse_args_output_dir(self) -> None:
        """Test parsing --output-dir argument."""
        with patch("sys.argv", ["list_instances.py", "--app-id", "test-app", "--output-dir", "/tmp"]):
            args = parse_args()
            assert args.output_dir == "/tmp"


class TestFormatInstanceTable:
    """Test table formatting functionality."""

    def test_format_empty_instances(self) -> None:
        """Test formatting empty instance list."""
        result = format_instance_table([])
        assert result == "No instances found."

    def test_format_single_instance(self) -> None:
        """Test formatting single instance."""
        instances = [{
            "app_name": "Test App",
            "app_id": "app-123",
            "instance_name": "Test Instance",
            "instance_id": "inst-456",
            "host_url": "https://example.com",
        }]
        result = format_instance_table(instances)
        
        assert "Test App" in result
        assert "app-123" in result
        assert "Test Instance" in result
        assert "inst-456" in result
        assert "https://example.com" in result
        assert "App Name" in result  # Header

    def test_format_multiple_instances(self) -> None:
        """Test formatting multiple instances."""
        instances = [
            {
                "app_name": "App 1",
                "app_id": "app-1",
                "instance_name": "Instance 1",
                "instance_id": "inst-1",
                "host_url": "https://app1.com",
            },
            {
                "app_name": "App 2",
                "app_id": "app-2",
                "instance_name": "Instance 2",
                "instance_id": "inst-2",
                "host_url": "https://app2.com",
            },
        ]
        result = format_instance_table(instances)
        
        assert "App 1" in result
        assert "App 2" in result
        assert "Instance 1" in result
        assert "Instance 2" in result

    def test_format_handles_none_values(self) -> None:
        """Test formatting handles None values gracefully."""
        instances = [{
            "app_name": None,
            "app_id": "app-123",
            "instance_name": None,
            "instance_id": "inst-456",
            "host_url": None,
        }]
        result = format_instance_table(instances)
        
        # Should not crash and should handle None values
        assert "app-123" in result
        assert "inst-456" in result
        # None values should be converted to empty strings
        lines = result.split('\n')
        data_line = [line for line in lines if 'app-123' in line][0]
        assert '|' in data_line  # Table structure preserved

    def test_format_handles_missing_keys(self) -> None:
        """Test formatting handles missing keys gracefully."""
        instances = [{
            "app_id": "app-123",
            "instance_id": "inst-456",
            # Missing app_name, instance_name, host_url
        }]
        result = format_instance_table(instances)
        
        # Should not crash and should handle missing keys
        assert "app-123" in result
        assert "inst-456" in result

    def test_format_column_widths(self) -> None:
        """Test that column widths are calculated correctly."""
        instances = [{
            "app_name": "Very Long Application Name That Should Set Column Width",
            "app_id": "app-123",
            "instance_name": "Short",
            "instance_id": "inst-456",
            "host_url": "https://example.com",
        }]
        result = format_instance_table(instances)
        
        lines = result.split('\n')
        header_line = lines[0]
        data_line = lines[2]  # Skip separator line
        
        # Both lines should have same length (properly aligned)
        assert len(header_line) == len(data_line)


class TestGetApplicationDetails:
    """Test application details fetching functionality."""

    @patch('list_instances.curl_json_or_exit')
    def test_get_application_details_success(self, mock_curl: Mock) -> None:
        """Test successful application details fetch."""
        mock_response = {
            "applicationId": "app-123",
            "applicationName": "Test App",
            "instances": [{"instanceId": "inst-1", "instanceName": "Instance 1"}]
        }
        mock_curl.return_value = mock_response
        
        # Mock EnvConfig
        mock_cfg = Mock()
        mock_cfg.apisec_api_url = "https://api.example.com/v1"
        mock_cfg.apisec_api_token = "test-token"
        
        result = get_application_details(mock_cfg, "app-123")
        
        assert result == mock_response
        mock_curl.assert_called_once()

    @patch('list_instances.curl_json_or_exit')
    def test_get_application_details_failure(self, mock_curl: Mock) -> None:
        """Test application details fetch failure."""
        mock_curl.side_effect = Exception("API Error")
        
        mock_cfg = Mock()
        mock_cfg.apisec_api_url = "https://api.example.com/v1"
        mock_cfg.apisec_api_token = "test-token"
        
        result = get_application_details(mock_cfg, "app-123")
        
        assert result is None

    @patch('list_instances.curl_json_or_exit')
    def test_get_application_details_verbose(self, mock_curl: Mock) -> None:
        """Test application details fetch with verbose flag."""
        mock_response = {"applicationId": "app-123"}
        mock_curl.return_value = mock_response
        
        mock_cfg = Mock()
        mock_cfg.apisec_api_url = "https://api.example.com/v1"
        mock_cfg.apisec_api_token = "test-token"
        
        get_application_details(mock_cfg, "app-123", verbose=True)
        
        # Check that verbose flag was passed
        call_args = mock_curl.call_args
        assert call_args[1]['verbose'] is True


class TestGetAllApplications:
    """Test all applications fetching functionality."""

    @patch('list_instances.curl_json_or_exit')
    def test_get_all_applications_success(self, mock_curl: Mock) -> None:
        """Test successful all applications fetch."""
        mock_response = {
            "applications": [
                {"applicationId": "app-1", "applicationName": "App 1"},
                {"applicationId": "app-2", "applicationName": "App 2"},
            ]
        }
        mock_curl.return_value = mock_response
        
        mock_cfg = Mock()
        mock_cfg.apisec_api_url = "https://api.example.com/v1"
        mock_cfg.apisec_api_token = "test-token"
        
        result = get_all_applications(mock_cfg)
        
        assert result == mock_response["applications"]
        mock_curl.assert_called_once()

    @patch('list_instances.curl_json_or_exit')
    def test_get_all_applications_empty_response(self, mock_curl: Mock) -> None:
        """Test all applications fetch with empty response."""
        mock_response = {"applications": []}
        mock_curl.return_value = mock_response
        
        mock_cfg = Mock()
        mock_cfg.apisec_api_url = "https://api.example.com/v1"
        mock_cfg.apisec_api_token = "test-token"
        
        result = get_all_applications(mock_cfg)
        
        assert result == []

    @patch('list_instances.curl_json_or_exit')
    def test_get_all_applications_no_applications_key(self, mock_curl: Mock) -> None:
        """Test all applications fetch when response has no applications key."""
        mock_response = {"other_key": "value"}
        mock_curl.return_value = mock_response
        
        mock_cfg = Mock()
        mock_cfg.apisec_api_url = "https://api.example.com/v1"
        mock_cfg.apisec_api_token = "test-token"
        
        result = get_all_applications(mock_cfg)
        
        assert result == []

    @patch('list_instances.curl_json_or_exit')
    def test_get_all_applications_failure(self, mock_curl: Mock) -> None:
        """Test all applications fetch failure."""
        mock_curl.side_effect = Exception("API Error")
        
        mock_cfg = Mock()
        mock_cfg.apisec_api_url = "https://api.example.com/v1"
        mock_cfg.apisec_api_token = "test-token"
        
        result = get_all_applications(mock_cfg)
        
        assert result is None

    @patch('list_instances.curl_json_or_exit')
    def test_get_all_applications_api_parameters(self, mock_curl: Mock) -> None:
        """Test that API parameters are correctly set (include=metadata + pageSize=100)."""
        mock_response = {"applications": []}
        mock_curl.return_value = mock_response
        
        mock_cfg = Mock()
        mock_cfg.apisec_api_url = "https://api.example.com/v1"
        mock_cfg.apisec_api_token = "test-token"
        
        get_all_applications(mock_cfg)
        
        # Check that curl_args contain the required parameters
        call_args = mock_curl.call_args[0][1]  # curl_args
        assert "-d" in call_args
        assert "include=metadata" in call_args
        assert "pageSize=100" in call_args
        assert "-G" in call_args  # Enable query parameters

    @patch('list_instances.curl_json_or_exit')
    def test_get_all_applications_verbose(self, mock_curl: Mock) -> None:
        """Test all applications fetch with verbose flag."""
        mock_response = {"applications": []}
        mock_curl.return_value = mock_response
        
        mock_cfg = Mock()
        mock_cfg.apisec_api_url = "https://api.example.com/v1"
        mock_cfg.apisec_api_token = "test-token"
        
        get_all_applications(mock_cfg, verbose=True)
        
        # Check that verbose flag was passed
        call_args = mock_curl.call_args
        assert call_args[1]['verbose'] is True


class TestInstanceDataHandling:
    """Test instance data processing and None value handling."""

    def test_instance_data_with_none_values(self) -> None:
        """Test that instance data with None values is handled correctly."""
        instances = [
            {
                "app_name": "Test App",
                "app_id": "app-123",
                "instance_name": None,  # None value
                "instance_id": "inst-456",
                "host_url": "https://example.com",
            }
        ]
        
        result = format_instance_table(instances)
        
        # Should not crash and should handle None gracefully
        assert "Test App" in result
        assert "app-123" in result
        assert "inst-456" in result
        assert "https://example.com" in result

    def test_instance_data_with_missing_keys(self) -> None:
        """Test that instance data with missing keys is handled correctly."""
        instances = [
            {
                "app_id": "app-123",
                "instance_id": "inst-456",
                # Missing other keys
            }
        ]
        
        result = format_instance_table(instances)
        
        # Should not crash and should handle missing keys gracefully
        assert "app-123" in result
        assert "inst-456" in result

    def test_instance_data_with_empty_strings(self) -> None:
        """Test that instance data with empty strings is handled correctly."""
        instances = [
            {
                "app_name": "",
                "app_id": "app-123",
                "instance_name": "",
                "instance_id": "inst-456",
                "host_url": "",
            }
        ]
        
        result = format_instance_table(instances)
        
        # Should handle empty strings gracefully
        assert "app-123" in result
        assert "inst-456" in result


if __name__ == "__main__":
    pytest.main([__file__])
