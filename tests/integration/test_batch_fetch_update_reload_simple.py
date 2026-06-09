"""Integration tests for batch_fetch_update_reload.py.

Why: Tests component interactions including subprocess calls to actual scripts,
decision tree (create vs reload), and end-to-end workflow with mocked API responses.
"""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path
from unittest.mock import Mock, patch

# Add scripts to path
SCRIPTS_DIR = Path(__file__).resolve().parents[2] / "scripts" / "examples"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from batch_fetch_update_reload import (
    AppEntry,
    create_app,
    fetch_spec,
    process_api_entry,
    reload_spec,
    trigger_scan,
)


class TestFetchSpec:
    """Test fetch_spec function with subprocess mocking."""

    @patch("subprocess.run")
    def test_fetch_spec_success(self, mock_run):
        """Test successful spec fetch."""
        mock_run.return_value = Mock(
            returncode=0,
            stdout=json.dumps({
                "status": "success",
                "data": {"output_file": "output/spec.json"}
            }),
        )

        result = fetch_spec(
            "https://api.example.com/openapi.json",
            "config/auth.json",
            "output",
            None,
            "test-correlation-id",
        )

        assert result == "output/spec.json"
        mock_run.assert_called_once()

    @patch("subprocess.run")
    def test_fetch_spec_failure(self, mock_run):
        """Test failed spec fetch."""
        mock_run.side_effect = subprocess.CalledProcessError(1, "cmd")

        result = fetch_spec(
            "https://api.example.com/openapi.json",
            "config/auth.json",
            "output",
            None,
            "test-correlation-id",
        )

        assert result is None

    @patch("subprocess.run")
    def test_fetch_spec_with_oauth_url(self, mock_run):
        """Test spec fetch with OAuth token URL."""
        mock_run.return_value = Mock(
            returncode=0,
            stdout=json.dumps({
                "status": "success",
                "data": {"output_file": "output/spec.json"}
            }),
        )

        oauth_url = "https://oauth.example.com/token"
        result = fetch_spec(
            "https://api.example.com/openapi.json",
            "config/auth.json",
            "output",
            oauth_url,
            "test-correlation-id",
        )

        assert result == "output/spec.json"

        # Verify env was passed
        call_kwargs = mock_run.call_args[1]
        assert call_kwargs.get("env") is not None
        assert call_kwargs["env"]["OAUTH_TOKEN_URL"] == oauth_url


class TestCreateApp:
    """Test create_app function with subprocess mocking."""

    @patch("subprocess.run")
    def test_create_app_success(self, mock_run):
        """Test successful app creation."""
        mock_run.return_value = Mock(
            returncode=0,
            stdout=json.dumps({
                "status": "success",
                "data": {
                    "applicationId": "app-123",
                    "instanceIds": ["inst-456"]
                }
            }),
        )

        result = create_app(
            "Test API",
            "output/spec.json",
            "https://gateway.example.com",
            "output",
            "test-correlation-id",
        )

        assert result == ("app-123", "inst-456")
        mock_run.assert_called_once()

    @patch("subprocess.run")
    def test_create_app_failure(self, mock_run):
        """Test failed app creation."""
        mock_run.side_effect = subprocess.CalledProcessError(1, "cmd")

        result = create_app(
            "Test API",
            "output/spec.json",
            "https://gateway.example.com",
            "output",
            "test-correlation-id",
        )

        assert result is None

    @patch("subprocess.run")
    def test_create_app_with_utf8_name(self, mock_run):
        """Test app creation with UTF-8 name."""
        mock_run.return_value = Mock(
            returncode=0,
            stdout=json.dumps({
                "status": "success",
                "data": {
                    "applicationId": "app-123",
                    "instanceIds": ["inst-456"]
                }
            }),
        )

        result = create_app(
            "TEST Benutzer-API München",
            "output/spec.json",
            "https://gateway.example.com",
            "output",
            "test-correlation-id",
        )

        assert result == ("app-123", "inst-456")


class TestReloadSpec:
    """Test reload_spec function with subprocess mocking."""

    @patch("subprocess.run")
    def test_reload_spec_success(self, mock_run):
        """Test successful spec reload."""
        mock_run.return_value = Mock(
            returncode=0,
            stdout=json.dumps({"status": "success"}),
        )

        result = reload_spec(
            "app-123",
            "inst-456",
            "output/spec.json",
            {
                "retain_endpoint_configs": True,
                "retain_param_values": False,
                "remove_missing_endpoints": True,
            },
            "output",
            "test-correlation-id",
        )

        assert result is True
        mock_run.assert_called_once()

        # Verify reload options were passed correctly
        cmd = mock_run.call_args[0][0]
        assert "--retain-endpoint-configs" in cmd
        assert "--no-retain-param-values" in cmd
        assert "--remove-missing-endpoints" in cmd

    @patch("subprocess.run")
    def test_reload_spec_failure(self, mock_run):
        """Test failed spec reload."""
        mock_run.side_effect = subprocess.CalledProcessError(1, "cmd")

        result = reload_spec(
            "app-123",
            "inst-456",
            "output/spec.json",
            {},
            "output",
            "test-correlation-id",
        )

        assert result is False

    @patch("subprocess.run")
    def test_reload_spec_with_all_options_false(self, mock_run):
        """Test reload with all options set to false."""
        mock_run.return_value = Mock(
            returncode=0,
            stdout=json.dumps({"status": "success"}),
        )

        result = reload_spec(
            "app-123",
            "inst-456",
            "output/spec.json",
            {
                "retain_endpoint_configs": False,
                "retain_param_values": False,
                "remove_missing_endpoints": False,
            },
            "output",
            "test-correlation-id",
        )

        assert result is True

        # Verify all options were negated
        cmd = mock_run.call_args[0][0]
        assert "--no-retain-endpoint-configs" in cmd
        assert "--no-retain-param-values" in cmd
        assert "--no-remove-missing-endpoints" in cmd


class TestTriggerScan:
    """Test trigger_scan function with subprocess mocking."""

    @patch("subprocess.run")
    def test_trigger_scan_success(self, mock_run):
        """Test successful scan trigger."""
        mock_run.return_value = Mock(
            returncode=0,
            stdout=json.dumps({
                "status": "success",
                "data": {"scanId": "scan-789"}
            }),
        )

        result = trigger_scan(
            "app-123",
            "inst-456",
            "output",
            "test-correlation-id",
        )

        assert result == "scan-789"
        mock_run.assert_called_once()

    @patch("subprocess.run")
    def test_trigger_scan_failure(self, mock_run):
        """Test failed scan trigger (non-fatal)."""
        mock_run.side_effect = subprocess.CalledProcessError(1, "cmd")

        result = trigger_scan(
            "app-123",
            "inst-456",
            "output",
            "test-correlation-id",
        )

        assert result is None


class TestProcessApiEntry:
    """Test process_api_entry with complete workflow mocking."""

    @patch("batch_fetch_update_reload.fetch_spec")
    @patch("batch_fetch_update_reload.create_app")
    def test_process_new_app_without_scan(self, mock_create, mock_fetch):
        """Test processing new app (no app_id) without scanning."""
        mock_fetch.return_value = "output/spec.json"
        mock_create.return_value = ("app-new-123", "inst-new-456")

        entry = AppEntry(
            spec_url="https://api.example.com/openapi.json",
            app_name="New API",
            host_url="https://gateway.example.com",
            auth_config_path="config/auth.json",
            reload_options={},
            app_id="",
            instance_id="",
        )

        result = process_api_entry(
            entry,
            "TEST",
            False,
            "output",
            None,
            "test-correlation-id",
        )

        assert result.status == "success"
        assert result.operation == "create"
        assert result.app_id == "app-new-123"
        assert result.instance_id == "inst-new-456"
        assert result.scan_id == ""

        mock_fetch.assert_called_once()
        mock_create.assert_called_once_with(
            "TEST New API",
            "output/spec.json",
            "https://gateway.example.com",
            "output",
            "test-correlation-id",
        )

    @patch("batch_fetch_update_reload.fetch_spec")
    @patch("batch_fetch_update_reload.reload_spec")
    def test_process_existing_app_without_scan(self, mock_reload, mock_fetch):
        """Test processing existing app (has app_id) without scanning."""
        mock_fetch.return_value = "output/spec.json"
        mock_reload.return_value = True

        entry = AppEntry(
            spec_url="https://api.example.com/openapi.json",
            app_name="Existing API",
            host_url="https://gateway.example.com",
            auth_config_path="config/auth.json",
            reload_options={"retain_endpoint_configs": True},
            app_id="app-existing-123",
            instance_id="inst-existing-456",
        )

        result = process_api_entry(
            entry,
            "PROD",
            False,
            "output",
            None,
            "test-correlation-id",
        )

        assert result.status == "success"
        assert result.operation == "reload"
        assert result.app_id == "app-existing-123"
        assert result.instance_id == "inst-existing-456"
        assert result.scan_id == ""

        mock_fetch.assert_called_once()
        mock_reload.assert_called_once_with(
            "app-existing-123",
            "inst-existing-456",
            "output/spec.json",
            {"retain_endpoint_configs": True},
            "output",
            "test-correlation-id",
        )

    @patch("batch_fetch_update_reload.fetch_spec")
    @patch("batch_fetch_update_reload.create_app")
    @patch("batch_fetch_update_reload.trigger_scan")
    def test_process_new_app_with_scan(self, mock_scan, mock_create, mock_fetch):
        """Test processing new app with scan enabled."""
        mock_fetch.return_value = "output/spec.json"
        mock_create.return_value = ("app-new-123", "inst-new-456")
        mock_scan.return_value = "scan-789"

        entry = AppEntry(
            spec_url="https://api.example.com/openapi.json",
            app_name="New API",
            host_url="https://gateway.example.com",
            auth_config_path="config/auth.json",
            reload_options={},
            app_id="",
            instance_id="",
        )

        result = process_api_entry(
            entry,
            None,
            True,  # Enable scanning
            "output",
            None,
            "test-correlation-id",
        )

        assert result.status == "success"
        assert result.operation == "create"
        assert result.scan_id == "scan-789"

        mock_scan.assert_called_once_with(
            "app-new-123",
            "inst-new-456",
            "output",
            "test-correlation-id",
        )

    @patch("batch_fetch_update_reload.fetch_spec")
    def test_process_failed_fetch(self, mock_fetch):
        """Test processing when spec fetch fails."""
        mock_fetch.return_value = None

        entry = AppEntry(
            spec_url="https://api.example.com/openapi.json",
            app_name="Failed API",
            host_url="https://gateway.example.com",
            auth_config_path="config/auth.json",
            reload_options={},
            app_id="",
            instance_id="",
        )

        result = process_api_entry(
            entry,
            None,
            False,
            "output",
            None,
            "test-correlation-id",
        )

        assert result.status == "failed_fetch"
        assert result.operation == "fetch"
        assert result.error_message == "Failed to fetch OpenAPI spec"

    @patch("batch_fetch_update_reload.fetch_spec")
    @patch("batch_fetch_update_reload.create_app")
    def test_process_failed_create(self, mock_create, mock_fetch):
        """Test processing when app creation fails."""
        mock_fetch.return_value = "output/spec.json"
        mock_create.return_value = None

        entry = AppEntry(
            spec_url="https://api.example.com/openapi.json",
            app_name="Failed Create",
            host_url="https://gateway.example.com",
            auth_config_path="config/auth.json",
            reload_options={},
            app_id="",
            instance_id="",
        )

        result = process_api_entry(
            entry,
            None,
            False,
            "output",
            None,
            "test-correlation-id",
        )

        assert result.status == "failed_create"
        assert result.operation == "create"
        assert result.error_message == "Failed to create application"

    @patch("batch_fetch_update_reload.fetch_spec")
    @patch("batch_fetch_update_reload.reload_spec")
    def test_process_failed_reload(self, mock_reload, mock_fetch):
        """Test processing when spec reload fails."""
        mock_fetch.return_value = "output/spec.json"
        mock_reload.return_value = False

        entry = AppEntry(
            spec_url="https://api.example.com/openapi.json",
            app_name="Failed Reload",
            host_url="https://gateway.example.com",
            auth_config_path="config/auth.json",
            reload_options={},
            app_id="app-123",
            instance_id="inst-456",
        )

        result = process_api_entry(
            entry,
            None,
            False,
            "output",
            None,
            "test-correlation-id",
        )

        assert result.status == "failed_reload"
        assert result.operation == "reload"
        assert result.error_message == "Failed to reload spec"


class TestWorkflowDecisionTree:
    """Test complete decision tree for create vs reload."""

    @patch("batch_fetch_update_reload.fetch_spec")
    @patch("batch_fetch_update_reload.create_app")
    @patch("batch_fetch_update_reload.reload_spec")
    def test_decision_tree_all_new_apps(self, mock_reload, mock_create, mock_fetch):
        """Test workflow with all new apps (no app_ids)."""
        mock_fetch.return_value = "output/spec.json"
        mock_create.return_value = ("app-123", "inst-456")

        entries = [
            AppEntry(
                spec_url="https://api1.example.com/openapi.json",
                app_name="API 1",
                host_url="https://gateway1.example.com",
                auth_config_path="config/auth1.json",
                reload_options={},
                app_id="",
                instance_id="",
            ),
            AppEntry(
                spec_url="https://api2.example.com/openapi.json",
                app_name="API 2",
                host_url="https://gateway2.example.com",
                auth_config_path="config/auth2.json",
                reload_options={},
                app_id="",
                instance_id="",
            ),
        ]

        results = []
        for entry in entries:
            result = process_api_entry(entry, None, False, "output", None, "test-id")
            results.append(result)

        assert all(r.operation == "create" for r in results)
        assert mock_create.call_count == 2
        assert mock_reload.call_count == 0

    @patch("batch_fetch_update_reload.fetch_spec")
    @patch("batch_fetch_update_reload.create_app")
    @patch("batch_fetch_update_reload.reload_spec")
    def test_decision_tree_all_existing_apps(self, mock_reload, mock_create, mock_fetch):
        """Test workflow with all existing apps (have app_ids)."""
        mock_fetch.return_value = "output/spec.json"
        mock_reload.return_value = True

        entries = [
            AppEntry(
                spec_url="https://api1.example.com/openapi.json",
                app_name="API 1",
                host_url="https://gateway1.example.com",
                auth_config_path="config/auth1.json",
                reload_options={},
                app_id="app-1",
                instance_id="inst-1",
            ),
            AppEntry(
                spec_url="https://api2.example.com/openapi.json",
                app_name="API 2",
                host_url="https://gateway2.example.com",
                auth_config_path="config/auth2.json",
                reload_options={},
                app_id="app-2",
                instance_id="inst-2",
            ),
        ]

        results = []
        for entry in entries:
            result = process_api_entry(entry, None, False, "output", None, "test-id")
            results.append(result)

        assert all(r.operation == "reload" for r in results)
        assert mock_create.call_count == 0
        assert mock_reload.call_count == 2

    @patch("batch_fetch_update_reload.fetch_spec")
    @patch("batch_fetch_update_reload.create_app")
    @patch("batch_fetch_update_reload.reload_spec")
    def test_decision_tree_mixed_apps(self, mock_reload, mock_create, mock_fetch):
        """Test workflow with mix of new and existing apps."""
        mock_fetch.return_value = "output/spec.json"
        mock_create.return_value = ("app-new", "inst-new")
        mock_reload.return_value = True

        entries = [
            AppEntry(
                spec_url="https://api1.example.com/openapi.json",
                app_name="New API",
                host_url="https://gateway1.example.com",
                auth_config_path="config/auth1.json",
                reload_options={},
                app_id="",
                instance_id="",
            ),
            AppEntry(
                spec_url="https://api2.example.com/openapi.json",
                app_name="Existing API",
                host_url="https://gateway2.example.com",
                auth_config_path="config/auth2.json",
                reload_options={},
                app_id="app-existing",
                instance_id="inst-existing",
            ),
        ]

        results = []
        for entry in entries:
            result = process_api_entry(entry, None, False, "output", None, "test-id")
            results.append(result)

        assert results[0].operation == "create"
        assert results[1].operation == "reload"
        assert mock_create.call_count == 1
        assert mock_reload.call_count == 1

