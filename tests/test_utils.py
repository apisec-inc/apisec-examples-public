#!/usr/bin/env python3
"""Test utilities and helpers for python-scripts tests."""

from __future__ import annotations

import json
import os
import subprocess
from pathlib import Path
from typing import Any

import pytest


class TestEnvironment:
    """Helper class for managing test environments."""
    
    @staticmethod
    def get_standard_env() -> dict[str, str]:
        """Get standard test environment variables."""
        return {
            "APISEC_API_URL": "https://api.apisecapps.com/v1",
            "APISEC_API_TOKEN": "test-token-123",
            "APISEC_OUTPUT_DIR": "output",
            "APISEC_HOST": "https://api.apisecapps.com"
        }
    
    @staticmethod
    def get_invalid_env() -> dict[str, str]:
        """Get environment with invalid API URL for error testing."""
        return {
            "APISEC_API_URL": "https://api.invalid.local/v1",
            "APISEC_API_TOKEN": "test-token-123",
            "APISEC_OUTPUT_DIR": "output"
        }
    
    @staticmethod
    def get_missing_token_env() -> dict[str, str]:
        """Get environment missing API token."""
        return {
            "APISEC_API_URL": "https://api.apisecapps.com/v1",
            "APISEC_OUTPUT_DIR": "output"
        }


class ScriptRunner:
    """Helper class for running scripts in tests."""
    
    def __init__(self, root_dir: Path | None = None):
        self.root_dir = root_dir or Path(__file__).resolve().parents[1]
        self.scripts_dir = self.root_dir / "scripts"
    
    def run_script(self, script_name: str, args: list[str], env: dict[str, str] | None = None) -> tuple[int, str, str]:
        """Run a script and return (returncode, stdout, stderr)."""
        script_path = self.scripts_dir / script_name
        
        full_cmd = ["uv", "run", "python", str(script_path)] + args
        env_vars = os.environ.copy()
        if env:
            env_vars.update(env)
        
        proc = subprocess.run(
            full_cmd,
            capture_output=True,
            text=True,
            check=False,
            env=env_vars,
        )
        return proc.returncode, proc.stdout, proc.stderr
    
    def run_with_standard_env(self, script_name: str, args: list[str]) -> tuple[int, str, str]:
        """Run script with standard test environment."""
        return self.run_script(script_name, args, TestEnvironment.get_standard_env())
    
    def run_with_invalid_env(self, script_name: str, args: list[str]) -> tuple[int, str, str]:
        """Run script with invalid environment for error testing."""
        return self.run_script(script_name, args, TestEnvironment.get_invalid_env())


class JSONValidator:
    """Helper class for validating JSON output."""
    
    @staticmethod
    def parse_output(stdout: str) -> dict[str, Any] | None:
        """Parse JSON output from script stdout."""
        try:
            return json.loads(stdout)
        except json.JSONDecodeError:
            return None
    
    @staticmethod
    def assert_envelope_structure(output_data: dict[str, Any], script_name: str) -> None:
        """Assert that output follows the JSON envelope pattern."""
        assert "script" in output_data, f"Missing 'script' field in {output_data}"
        assert "version" in output_data, f"Missing 'version' field in {output_data}"
        assert "status" in output_data, f"Missing 'status' field in {output_data}"
        assert "timestamp" in output_data, f"Missing 'timestamp' field in {output_data}"
        assert "request_id" in output_data, f"Missing 'request_id' field in {output_data}"
        
        assert output_data["script"] == script_name, f"Expected script '{script_name}', got '{output_data['script']}'"
        assert output_data["version"] == "v1", f"Expected version 'v1', got '{output_data['version']}'"
        assert output_data["status"] in ["success", "error"], f"Invalid status: {output_data['status']}"
    
    @staticmethod
    def assert_success_output(output_data: dict[str, Any], script_name: str) -> None:
        """Assert successful JSON output structure."""
        JSONValidator.assert_envelope_structure(output_data, script_name)
        assert output_data["status"] == "success", f"Expected success, got {output_data['status']}"
        assert "data" in output_data, "Missing 'data' field in success output"
    
    @staticmethod
    def assert_error_output(output_data: dict[str, Any], script_name: str) -> None:
        """Assert error JSON output structure."""
        JSONValidator.assert_envelope_structure(output_data, script_name)
        assert output_data["status"] == "error", f"Expected error, got {output_data['status']}"
        assert "error" in output_data, "Missing 'error' field in error output"


class FileHelper:
    """Helper class for file operations in tests."""
    
    @staticmethod
    def create_temp_spec_file(tmp_path: Path, spec_data: dict[str, Any]) -> Path:
        """Create a temporary OpenAPI spec file for testing."""
        spec_file = tmp_path / "openapi.json"
        spec_file.write_text(json.dumps(spec_data, indent=2))
        return spec_file
    
    @staticmethod
    def create_temp_config_file(tmp_path: Path, config_data: dict[str, Any]) -> Path:
        """Create a temporary config file for testing."""
        config_file = tmp_path / "config.json"
        config_file.write_text(json.dumps(config_data, indent=2))
        return config_file
    
    @staticmethod
    def create_temp_yaml_file(tmp_path: Path, yaml_content: str) -> Path:
        """Create a temporary YAML file for testing."""
        yaml_file = tmp_path / "spec.yaml"
        yaml_file.write_text(yaml_content)
        return yaml_file


class MockData:
    """Mock data for testing."""
    
    SAMPLE_OPENAPI_SPEC = {
        "openapi": "3.0.0",
        "info": {
            "title": "Test API",
            "version": "1.0.0",
            "description": "A test API for unit testing"
        },
        "servers": [
            {"url": "https://api.example.com", "description": "Production server"}
        ],
        "paths": {
            "/users": {
                "get": {
                    "summary": "List users",
                    "responses": {
                        "200": {
                            "description": "Successful response",
                            "content": {
                                "application/json": {
                                    "schema": {
                                        "type": "array",
                                        "items": {"type": "object"}
                                    }
                                }
                            }
                        }
                    }
                }
            }
        }
    }
    
    SAMPLE_APP_RESPONSE = {
        "applicationId": "app-123",
        "name": "Test Application",
        "description": "A test application",
        "instances": [
            {
                "instanceId": "inst-456",
                "hostUrl": "https://api.example.com",
                "status": "active"
            }
        ]
    }
    
    SAMPLE_INSTANCE_RESPONSE = {
        "instanceId": "inst-456",
        "applicationId": "app-123",
        "hostUrl": "https://api.example.com",
        "status": "active",
        "createdAt": "2025-01-01T00:00:00Z"
    }
    
    SAMPLE_SCAN_RESPONSE = {
        "scanId": "scan-789",
        "applicationId": "app-123",
        "instanceId": "inst-456",
        "status": "completed",
        "startTime": "2025-01-01T12:00:00Z",
        "endTime": "2025-01-01T12:30:00Z"
    }


# Convenience fixtures
@pytest.fixture
def script_runner() -> ScriptRunner:
    """Get a ScriptRunner instance."""
    return ScriptRunner()


@pytest.fixture
def json_validator() -> JSONValidator:
    """Get a JSONValidator instance."""
    return JSONValidator()


@pytest.fixture
def file_helper() -> FileHelper:
    """Get a FileHelper instance."""
    return FileHelper()


@pytest.fixture
def mock_data() -> MockData:
    """Get mock data for testing."""
    return MockData()
