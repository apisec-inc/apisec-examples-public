#!/usr/bin/env python3
"""Shared test fixtures and utilities for python-scripts tests."""

from __future__ import annotations

import json
import os
import subprocess
from pathlib import Path
from typing import Any

import pytest


# Test data fixtures
@pytest.fixture
def sample_openapi_spec() -> dict[str, Any]:
    """Sample OpenAPI spec for testing."""
    return {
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
            },
            "/users/{id}": {
                "get": {
                    "summary": "Get user by ID",
                    "parameters": [
                        {
                            "name": "id",
                            "in": "path",
                            "required": True,
                            "schema": {"type": "string"}
                        }
                    ],
                    "responses": {
                        "200": {
                            "description": "Successful response",
                            "content": {
                                "application/json": {
                                    "schema": {"type": "object"}
                                }
                            }
                        }
                    }
                }
            }
        }
    }


@pytest.fixture
def sample_app_response() -> dict[str, Any]:
    """Sample application API response."""
    return {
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


@pytest.fixture
def sample_instance_response() -> dict[str, Any]:
    """Sample instance API response."""
    return {
        "instanceId": "inst-456",
        "applicationId": "app-123",
        "hostUrl": "https://api.example.com",
        "status": "active",
        "createdAt": "2025-01-01T00:00:00Z",
        "lastScannedAt": "2025-01-01T12:00:00Z"
    }


@pytest.fixture
def sample_scan_response() -> dict[str, Any]:
    """Sample scan API response."""
    return {
        "scanId": "scan-789",
        "applicationId": "app-123",
        "instanceId": "inst-456",
        "status": "completed",
        "startTime": "2025-01-01T12:00:00Z",
        "endTime": "2025-01-01T12:30:00Z",
        "findings": {
            "total": 5,
            "critical": 1,
            "high": 2,
            "medium": 2,
            "low": 0
        }
    }


# Environment fixtures
@pytest.fixture
def test_env() -> dict[str, str]:
    """Standard test environment variables."""
    return {
        "APISEC_API_URL": "https://api.apisecapps.com/v1",
        "APISEC_API_TOKEN": "test-token-123",
        "APISEC_OUTPUT_DIR": "output",
        "APISEC_HOST": "https://api.apisecapps.com"
    }


@pytest.fixture
def invalid_env() -> dict[str, str]:
    """Environment with invalid API URL for testing error handling."""
    return {
        "APISEC_API_URL": "https://api.invalid.local/v1",
        "APISEC_API_TOKEN": "test-token-123",
        "APISEC_OUTPUT_DIR": "output"
    }


# Utility functions
def run_script(script_name: str, args: list[str], env: dict[str, str] | None = None) -> tuple[int, str, str]:
    """Run a script and return (returncode, stdout, stderr)."""
    root = Path(__file__).resolve().parents[1]
    script_path = root / "scripts" / script_name
    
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


def parse_json_output(stdout: str) -> dict[str, Any] | None:
    """Parse JSON output from script stdout."""
    try:
        return json.loads(stdout)
    except json.JSONDecodeError:
        return None


def assert_json_envelope(output_data: dict[str, Any], script_name: str) -> None:
    """Assert that output follows the JSON envelope pattern."""
    assert "script" in output_data
    assert "version" in output_data
    assert "status" in output_data
    assert "timestamp" in output_data
    assert "request_id" in output_data
    assert output_data["script"] == script_name
    assert output_data["version"] == "v1"
    assert output_data["status"] in ["success", "error"]


def create_temp_spec_file(tmp_path: Path, spec_data: dict[str, Any]) -> Path:
    """Create a temporary OpenAPI spec file for testing."""
    spec_file = tmp_path / "openapi.json"
    spec_file.write_text(json.dumps(spec_data, indent=2))
    return spec_file


def create_temp_config_file(tmp_path: Path, config_data: dict[str, Any]) -> Path:
    """Create a temporary config file for testing."""
    config_file = tmp_path / "config.json"
    config_file.write_text(json.dumps(config_data, indent=2))
    return config_file


# Mock data for API responses
MOCK_API_RESPONSES = {
    "applications": {
        "list": {
            "applications": [
                {
                    "applicationId": "app-123",
                    "name": "Test App 1",
                    "description": "First test application"
                },
                {
                    "applicationId": "app-456", 
                    "name": "Test App 2",
                    "description": "Second test application"
                }
            ],
            "nextToken": None
        },
        "get": {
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
    },
    "instances": {
        "list": {
            "instances": [
                {
                    "instanceId": "inst-456",
                    "applicationId": "app-123",
                    "hostUrl": "https://api.example.com",
                    "status": "active"
                }
            ],
            "nextToken": None
        },
        "get": {
            "instanceId": "inst-456",
            "applicationId": "app-123",
            "hostUrl": "https://api.example.com",
            "status": "active",
            "createdAt": "2025-01-01T00:00:00Z"
        }
    },
    "scans": {
        "list": {
            "scans": [
                {
                    "scanId": "scan-789",
                    "applicationId": "app-123",
                    "instanceId": "inst-456",
                    "status": "completed",
                    "startTime": "2025-01-01T12:00:00Z"
                }
            ],
            "nextToken": None
        },
        "get": {
            "scanId": "scan-789",
            "applicationId": "app-123",
            "instanceId": "inst-456",
            "status": "completed",
            "startTime": "2025-01-01T12:00:00Z",
            "endTime": "2025-01-01T12:30:00Z"
        }
    }
}


@pytest.fixture
def mock_api_responses() -> dict[str, Any]:
    """Mock API responses for testing."""
    return MOCK_API_RESPONSES


# Test markers
def pytest_configure(config):
    """Configure pytest markers."""
    config.addinivalue_line("markers", "unit: Unit tests")
    config.addinivalue_line("markers", "integration: Integration tests")
    config.addinivalue_line("markers", "e2e: End-to-end tests")
    config.addinivalue_line("markers", "slow: Slow running tests")
    config.addinivalue_line("markers", "network: Tests that require network access")
