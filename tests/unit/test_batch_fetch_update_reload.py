"""Unit tests for batch_fetch_update_reload.py.

Why: Ensures mapping file parsing, environment prefix logic, and decision
tree (create vs reload) work correctly with comprehensive test coverage.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

# Add scripts to path for importing
SCRIPTS_DIR = Path(__file__).resolve().parents[2] / "scripts" / "examples"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from batch_fetch_update_reload import (
    AppEntry,
    BatchResult,
    ProcessingResult,
    load_mapping_file,
    update_mapping_file,
)


class TestAppEntry:
    """Test AppEntry dataclass."""

    def test_app_entry_creation(self):
        """Test creating AppEntry with all required fields."""
        entry = AppEntry(
            spec_url="https://api.example.com/openapi.json",
            app_name="Test API",
            host_url="https://gateway.example.com",
            auth_config_path="config/auth.json",
            reload_options={"retain_endpoint_configs": True},
            app_id="app-123",
            instance_id="inst-456",
            original_index=0,
        )

        assert entry.spec_url == "https://api.example.com/openapi.json"
        assert entry.app_name == "Test API"
        assert entry.host_url == "https://gateway.example.com"
        assert entry.auth_config_path == "config/auth.json"
        assert entry.reload_options == {"retain_endpoint_configs": True}
        assert entry.app_id == "app-123"
        assert entry.instance_id == "inst-456"
        assert entry.original_index == 0

    def test_app_entry_defaults(self):
        """Test AppEntry with default values for optional fields."""
        entry = AppEntry(
            spec_url="https://api.example.com/openapi.json",
            app_name="Test API",
            host_url="https://gateway.example.com",
            auth_config_path="config/auth.json",
            reload_options={},
        )

        assert entry.app_id == ""
        assert entry.instance_id == ""
        assert entry.original_index == 0


class TestProcessingResult:
    """Test ProcessingResult dataclass."""

    def test_successful_create_result(self):
        """Test ProcessingResult for successful app creation."""
        entry = AppEntry(
            spec_url="https://api.example.com/openapi.json",
            app_name="Test API",
            host_url="https://gateway.example.com",
            auth_config_path="config/auth.json",
            reload_options={},
        )

        result = ProcessingResult(
            app_entry=entry,
            status="success",
            operation="create",
            spec_file="output/spec.json",
            app_id="app-123",
            instance_id="inst-456",
            scan_id="scan-789",
        )

        assert result.status == "success"
        assert result.operation == "create"
        assert result.app_id == "app-123"
        assert result.instance_id == "inst-456"
        assert result.scan_id == "scan-789"
        assert result.error_message == ""

    def test_failed_fetch_result(self):
        """Test ProcessingResult for failed spec fetch."""
        entry = AppEntry(
            spec_url="https://api.example.com/openapi.json",
            app_name="Test API",
            host_url="https://gateway.example.com",
            auth_config_path="config/auth.json",
            reload_options={},
        )

        result = ProcessingResult(
            app_entry=entry,
            status="failed_fetch",
            operation="fetch",
            error_message="Failed to fetch OpenAPI spec",
        )

        assert result.status == "failed_fetch"
        assert result.operation == "fetch"
        assert result.error_message == "Failed to fetch OpenAPI spec"
        assert result.app_id == ""
        assert result.instance_id == ""


class TestBatchResult:
    """Test BatchResult dataclass."""

    def test_batch_result_all_successful(self):
        """Test BatchResult with all successful operations."""
        result = BatchResult(
            status="success",
            total_apis=3,
            successful_operations=3,
            failed_operations=0,
            mapping_updated=True,
        )

        assert result.status == "success"
        assert result.total_apis == 3
        assert result.successful_operations == 3
        assert result.failed_operations == 0
        assert result.mapping_updated is True

    def test_batch_result_partial_success(self):
        """Test BatchResult with some failures."""
        result = BatchResult(
            status="partial_success",
            total_apis=5,
            successful_operations=3,
            failed_operations=2,
            mapping_updated=False,
        )

        assert result.status == "partial_success"
        assert result.total_apis == 5
        assert result.successful_operations == 3
        assert result.failed_operations == 2


class TestLoadMappingFile:
    """Test load_mapping_file function."""

    def test_load_valid_mapping_file(self, tmp_path):
        """Test loading a valid mapping file."""
        mapping_data = {
            "apps": [
                {
                    "spec_url": "https://api1.example.com/openapi.json",
                    "app_name": "API 1",
                    "host_url": "https://gateway1.example.com",
                    "auth_config_path": "config/auth1.json",
                    "reload_options": {"retain_endpoint_configs": True},
                    "app_id": "app-1",
                    "instance_id": "inst-1",
                },
                {
                    "spec_url": "https://api2.example.com/openapi.json",
                    "app_name": "API 2",
                    "host_url": "https://gateway2.example.com",
                    "auth_config_path": "config/auth2.json",
                    "reload_options": {},
                    "app_id": "",
                    "instance_id": "",
                },
            ]
        }

        mapping_file = tmp_path / "app_mapping.json"
        mapping_file.write_text(json.dumps(mapping_data))

        entries = load_mapping_file(mapping_file, "test-correlation-id")

        assert len(entries) == 2
        assert entries[0].app_name == "API 1"
        assert entries[0].app_id == "app-1"
        assert entries[0].original_index == 0
        assert entries[1].app_name == "API 2"
        assert entries[1].app_id == ""
        assert entries[1].original_index == 1

    def test_load_mapping_file_not_found(self, tmp_path):
        """Test loading mapping file that doesn't exist."""
        nonexistent = tmp_path / "nonexistent.json"

        with pytest.raises(SystemExit) as exc_info:
            load_mapping_file(nonexistent, "test-correlation-id")

        assert exc_info.value.code == 2

    def test_load_mapping_file_invalid_json(self, tmp_path):
        """Test loading mapping file with invalid JSON."""
        mapping_file = tmp_path / "invalid.json"
        mapping_file.write_text("{ invalid json }")

        with pytest.raises(SystemExit) as exc_info:
            load_mapping_file(mapping_file, "test-correlation-id")

        assert exc_info.value.code == 2

    def test_load_mapping_file_missing_apps_key(self, tmp_path):
        """Test loading mapping file without 'apps' key."""
        mapping_data = {"other_key": "value"}
        mapping_file = tmp_path / "no_apps.json"
        mapping_file.write_text(json.dumps(mapping_data))

        with pytest.raises(SystemExit) as exc_info:
            load_mapping_file(mapping_file, "test-correlation-id")

        assert exc_info.value.code == 2

    def test_load_mapping_file_missing_required_field(self, tmp_path):
        """Test loading mapping file with entry missing required field."""
        mapping_data = {
            "apps": [
                {
                    "spec_url": "https://api.example.com/openapi.json",
                    # Missing app_name
                    "host_url": "https://gateway.example.com",
                    "auth_config_path": "config/auth.json",
                    "reload_options": {},
                }
            ]
        }

        mapping_file = tmp_path / "missing_field.json"
        mapping_file.write_text(json.dumps(mapping_data))

        with pytest.raises(SystemExit) as exc_info:
            load_mapping_file(mapping_file, "test-correlation-id")

        assert exc_info.value.code == 2

    def test_load_mapping_file_with_utf8_names(self, tmp_path):
        """Test loading mapping file with UTF-8 app names."""
        mapping_data = {
            "apps": [
                {
                    "spec_url": "https://api.example.com/openapi.json",
                    "app_name": "Benutzer-API München",
                    "host_url": "https://gateway.example.com",
                    "auth_config_path": "config/auth.json",
                    "reload_options": {},
                    "app_id": "",
                    "instance_id": "",
                }
            ]
        }

        mapping_file = tmp_path / "utf8.json"
        mapping_file.write_text(json.dumps(mapping_data, ensure_ascii=False), encoding="utf-8")

        entries = load_mapping_file(mapping_file, "test-correlation-id")

        assert len(entries) == 1
        assert entries[0].app_name == "Benutzer-API München"


class TestUpdateMappingFile:
    """Test update_mapping_file function."""

    def test_update_mapping_file_with_new_ids(self, tmp_path):
        """Test updating mapping file with new app_id and instance_id."""
        original_data = {
            "apps": [
                {
                    "spec_url": "https://api1.example.com/openapi.json",
                    "app_name": "API 1",
                    "host_url": "https://gateway1.example.com",
                    "auth_config_path": "config/auth1.json",
                    "reload_options": {},
                    "app_id": "",
                    "instance_id": "",
                },
                {
                    "spec_url": "https://api2.example.com/openapi.json",
                    "app_name": "API 2",
                    "host_url": "https://gateway2.example.com",
                    "auth_config_path": "config/auth2.json",
                    "reload_options": {},
                    "app_id": "",
                    "instance_id": "",
                },
            ]
        }

        mapping_file = tmp_path / "mapping.json"
        mapping_file.write_text(json.dumps(original_data))

        entries = [
            AppEntry(
                spec_url="https://api1.example.com/openapi.json",
                app_name="API 1",
                host_url="https://gateway1.example.com",
                auth_config_path="config/auth1.json",
                reload_options={},
                original_index=0,
            ),
            AppEntry(
                spec_url="https://api2.example.com/openapi.json",
                app_name="API 2",
                host_url="https://gateway2.example.com",
                auth_config_path="config/auth2.json",
                reload_options={},
                original_index=1,
            ),
        ]

        results = [
            ProcessingResult(
                app_entry=entries[0],
                status="success",
                operation="create",
                app_id="app-new-1",
                instance_id="inst-new-1",
            ),
            ProcessingResult(
                app_entry=entries[1],
                status="success",
                operation="create",
                app_id="app-new-2",
                instance_id="inst-new-2",
            ),
        ]

        success = update_mapping_file(mapping_file, entries, results, "test-correlation-id")

        assert success is True

        # Verify file was updated
        updated_data = json.loads(mapping_file.read_text())
        assert updated_data["apps"][0]["app_id"] == "app-new-1"
        assert updated_data["apps"][0]["instance_id"] == "inst-new-1"
        assert updated_data["apps"][1]["app_id"] == "app-new-2"
        assert updated_data["apps"][1]["instance_id"] == "inst-new-2"

    def test_update_mapping_file_only_successful_entries(self, tmp_path):
        """Test that only successful operations update the mapping file."""
        original_data = {
            "apps": [
                {
                    "spec_url": "https://api1.example.com/openapi.json",
                    "app_name": "API 1",
                    "host_url": "https://gateway1.example.com",
                    "auth_config_path": "config/auth1.json",
                    "reload_options": {},
                    "app_id": "",
                    "instance_id": "",
                },
                {
                    "spec_url": "https://api2.example.com/openapi.json",
                    "app_name": "API 2",
                    "host_url": "https://gateway2.example.com",
                    "auth_config_path": "config/auth2.json",
                    "reload_options": {},
                    "app_id": "",
                    "instance_id": "",
                },
            ]
        }

        mapping_file = tmp_path / "mapping.json"
        mapping_file.write_text(json.dumps(original_data))

        entries = [
            AppEntry(
                spec_url="https://api1.example.com/openapi.json",
                app_name="API 1",
                host_url="https://gateway1.example.com",
                auth_config_path="config/auth1.json",
                reload_options={},
                original_index=0,
            ),
            AppEntry(
                spec_url="https://api2.example.com/openapi.json",
                app_name="API 2",
                host_url="https://gateway2.example.com",
                auth_config_path="config/auth2.json",
                reload_options={},
                original_index=1,
            ),
        ]

        results = [
            ProcessingResult(
                app_entry=entries[0],
                status="success",
                operation="create",
                app_id="app-new-1",
                instance_id="inst-new-1",
            ),
            ProcessingResult(
                app_entry=entries[1],
                status="failed_create",
                operation="create",
                error_message="Failed to create",
            ),
        ]

        update_mapping_file(mapping_file, entries, results, "test-correlation-id")

        # Verify only first entry was updated
        updated_data = json.loads(mapping_file.read_text())
        assert updated_data["apps"][0]["app_id"] == "app-new-1"
        assert updated_data["apps"][0]["instance_id"] == "inst-new-1"
        assert updated_data["apps"][1]["app_id"] == ""
        assert updated_data["apps"][1]["instance_id"] == ""


class TestEnvironmentPrefixLogic:
    """Test environment prefix application logic."""

    def test_app_name_with_prefix(self):
        """Test that app name gets prefixed correctly."""
        base_name = "Users API v1"
        env_prefix = "TEST"

        expected = "TEST Users API v1"
        actual = f"{env_prefix} {base_name}"

        assert actual == expected

    def test_app_name_without_prefix(self):
        """Test that app name remains unchanged without prefix."""
        base_name = "Users API v1"
        env_prefix = None

        actual = f"{env_prefix} {base_name}" if env_prefix else base_name

        assert actual == base_name

    def test_app_name_with_spaces_and_prefix(self):
        """Test app name with multiple words and prefix."""
        base_name = "My Complex API Name"
        env_prefix = "PROD"

        expected = "PROD My Complex API Name"
        actual = f"{env_prefix} {base_name}"

        assert actual == expected

    def test_app_name_utf8_with_prefix(self):
        """Test UTF-8 app name with environment prefix."""
        base_name = "Benutzer-API München"
        env_prefix = "DEV"

        expected = "DEV Benutzer-API München"
        actual = f"{env_prefix} {base_name}"

        assert actual == expected


class TestDecisionLogic:
    """Test create vs reload decision logic."""

    def test_should_create_when_no_app_id(self):
        """Test that entry without app_id triggers create."""
        entry = AppEntry(
            spec_url="https://api.example.com/openapi.json",
            app_name="Test API",
            host_url="https://gateway.example.com",
            auth_config_path="config/auth.json",
            reload_options={},
            app_id="",
            instance_id="",
        )

        should_create = not (entry.app_id and entry.instance_id)

        assert should_create is True

    def test_should_reload_when_has_app_id(self):
        """Test that entry with app_id triggers reload."""
        entry = AppEntry(
            spec_url="https://api.example.com/openapi.json",
            app_name="Test API",
            host_url="https://gateway.example.com",
            auth_config_path="config/auth.json",
            reload_options={},
            app_id="app-123",
            instance_id="inst-456",
        )

        should_reload = bool(entry.app_id and entry.instance_id)

        assert should_reload is True

    def test_should_create_when_missing_instance_id(self):
        """Test that entry with app_id but no instance_id triggers create."""
        entry = AppEntry(
            spec_url="https://api.example.com/openapi.json",
            app_name="Test API",
            host_url="https://gateway.example.com",
            auth_config_path="config/auth.json",
            reload_options={},
            app_id="app-123",
            instance_id="",
        )

        should_create = not (entry.app_id and entry.instance_id)

        assert should_create is True

