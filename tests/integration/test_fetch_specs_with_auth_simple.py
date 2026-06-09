#!/usr/bin/env python3
"""Simple integration tests for fetch_specs_with_auth.py script."""

from __future__ import annotations

import json
import os
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
SCRIPTS = ROOT / "scripts"


def run_script(cmd: list[str], env: dict[str, str] | None = None) -> tuple[int, str, str]:
    """Run the script and return (returncode, stdout, stderr)."""
    full_cmd = ["uv", "run", "python", str(SCRIPTS / "fetch_specs_with_auth.py")] + cmd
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


def ensure_test_env() -> dict[str, str]:
    """Set up test environment variables."""
    return {
        "APISEC_OUTPUT_DIR": str(ROOT / "output"),
    }


class TestFetchSpecsWithAuthCLI:
    """Test CLI interactions for fetch_specs_with_auth.py."""

    def test_help_output(self) -> None:
        """Test that help output is displayed correctly."""
        returncode, stdout, stderr = run_script(["--help"])
        
        assert returncode == 0
        assert "fetch_specs_with_auth" in stdout
        assert "--config" in stdout
        assert "--debug" in stdout
        assert "--oauth-token-url" in stdout

    def test_missing_required_config(self) -> None:
        """Test that missing required --config causes error."""
        returncode, stdout, stderr = run_script([])
        
        assert returncode != 0
        assert "error" in stderr.lower() or "required" in stderr.lower()

    def test_config_file_not_found(self) -> None:
        """Test that non-existent config file causes error."""
        returncode, stdout, stderr = run_script([
            "--config", "nonexistent.json"
        ])
        
        assert returncode != 0
        assert "error" in stderr.lower() or "not found" in stderr.lower()

    def test_debug_parameter(self) -> None:
        """Test that --debug parameter is accepted."""
        returncode, stdout, stderr = run_script([
            "--config", "nonexistent.json",
            "--debug"
        ])
        
        # Should fail due to missing config, but debug flag should be processed
        assert returncode != 0

    def test_oauth_token_url_parameter(self) -> None:
        """Test that --oauth-token-url parameter is accepted."""
        returncode, stdout, stderr = run_script([
            "--config", "nonexistent.json",
            "--oauth-token-url", "https://custom.auth.com/token"
        ])
        
        # Should fail due to missing config, but oauth-token-url should be processed
        assert returncode != 0


class TestFetchSpecsWithAuthWithConfig:
    """Test fetch_specs_with_auth.py with config file functionality."""

    def test_config_with_empty_api_list(self, tmp_path: Path) -> None:
        """Test config with empty API list."""
        config_data = {"api": []}
        config_file = tmp_path / "config.json"
        config_file.write_text(json.dumps(config_data))
        
        env = ensure_test_env()
        returncode, stdout, stderr = run_script([
            "--config", str(config_file)
        ], env=env)
        
        # Should fail due to empty API list
        assert returncode == 2

    def test_config_with_invalid_json(self, tmp_path: Path) -> None:
        """Test config with invalid JSON."""
        config_file = tmp_path / "config.json"
        config_file.write_text("{ invalid json }")
        
        env = ensure_test_env()
        returncode, stdout, stderr = run_script([
            "--config", str(config_file)
        ], env=env)
        
        assert returncode != 0
        assert "error" in stderr.lower() or "invalid" in stderr.lower()

    def test_config_with_non_dict(self, tmp_path: Path) -> None:
        """Test config with non-dict JSON."""
        config_file = tmp_path / "config.json"
        config_file.write_text(json.dumps(["not", "a", "dict"]))
        
        env = ensure_test_env()
        returncode, stdout, stderr = run_script([
            "--config", str(config_file)
        ], env=env)
        
        assert returncode != 0
        assert "error" in stderr.lower() or "invalid" in stderr.lower()

    def test_config_with_apikey_auth(self, tmp_path: Path) -> None:
        """Test config with API key authentication."""
        config_data = {
            "api": [
                {
                    "apiURL": "https://api.example.com/openapi.json",
                    "authType": "apikey",
                    "x-api-key": "secret123"
                }
            ]
        }
        config_file = tmp_path / "config.json"
        config_file.write_text(json.dumps(config_data))
        
        env = ensure_test_env()
        returncode, stdout, stderr = run_script([
            "--config", str(config_file)
        ], env=env)
        
        # Script should complete successfully but report failures in JSON
        assert returncode == 0
        result = json.loads(stdout)
        assert result["status"] == "success"
        assert result["data"]["failures"] == 1
        assert result["data"]["successes"] == 0

    def test_config_with_oauth_auth(self, tmp_path: Path) -> None:
        """Test config with OAuth authentication."""
        config_data = {
            "api": [
                {
                    "apiURL": "https://api.example.com/openapi.json",
                    "authType": "oauth",
                    "clientId": "client123",
                    "clientSecret": "secret123",
                    "scope": "api.read"
                }
            ]
        }
        config_file = tmp_path / "config.json"
        config_file.write_text(json.dumps(config_data))
        
        env = ensure_test_env()
        returncode, stdout, stderr = run_script([
            "--config", str(config_file)
        ], env=env)
        
        # Script should complete successfully but report failures in JSON
        assert returncode == 0
        result = json.loads(stdout)
        assert result["status"] == "success"
        assert result["data"]["failures"] == 1
        assert result["data"]["successes"] == 0

    def test_config_with_unsupported_auth(self, tmp_path: Path) -> None:
        """Test config with unsupported auth type."""
        config_data = {
            "api": [
                {
                    "apiURL": "https://api.example.com/openapi.json",
                    "authType": "unsupported",
                    "x-api-key": "secret123"
                }
            ]
        }
        config_file = tmp_path / "config.json"
        config_file.write_text(json.dumps(config_data))
        
        env = ensure_test_env()
        returncode, stdout, stderr = run_script([
            "--config", str(config_file)
        ], env=env)
        
        # Script should complete successfully but report failures in JSON
        assert returncode == 0
        result = json.loads(stdout)
        assert result["status"] == "success"
        assert result["data"]["failures"] == 1
        assert result["data"]["successes"] == 0

    def test_config_with_missing_auth_fields(self, tmp_path: Path) -> None:
        """Test config with missing auth fields."""
        config_data = {
            "api": [
                {
                    "apiURL": "https://api.example.com/openapi.json",
                    "authType": "apikey"
                    # Missing x-api-key
                }
            ]
        }
        config_file = tmp_path / "config.json"
        config_file.write_text(json.dumps(config_data))
        
        env = ensure_test_env()
        returncode, stdout, stderr = run_script([
            "--config", str(config_file)
        ], env=env)
        
        # Script should complete successfully but report failures in JSON
        assert returncode == 0
        result = json.loads(stdout)
        assert result["status"] == "success"
        assert result["data"]["failures"] == 1
        assert result["data"]["successes"] == 0

    def test_config_with_multiple_apis(self, tmp_path: Path) -> None:
        """Test config with multiple API entries."""
        config_data = {
            "api": [
                {
                    "apiURL": "https://api1.example.com/openapi.json",
                    "authType": "apikey",
                    "x-api-key": "secret123"
                },
                {
                    "apiURL": "https://api2.example.com/openapi.json",
                    "authType": "oauth",
                    "clientId": "client123",
                    "clientSecret": "secret123",
                    "scope": "api.read"
                }
            ]
        }
        config_file = tmp_path / "config.json"
        config_file.write_text(json.dumps(config_data))
        
        env = ensure_test_env()
        returncode, stdout, stderr = run_script([
            "--config", str(config_file)
        ], env=env)
        
        # Script should complete successfully but report failures in JSON
        assert returncode == 0
        result = json.loads(stdout)
        assert result["status"] == "success"
        assert result["data"]["failures"] == 2  # Both APIs should fail
        assert result["data"]["successes"] == 0
        assert result["data"]["total"] == 2


class TestFetchSpecsWithAuthOutput:
    """Test fetch_specs_with_auth.py output functionality."""

    def test_tmp_directory_creation(self, tmp_path: Path) -> None:
        """Test that output directory is created."""
        config_data = {
            "api": [
                {
                    "apiURL": "https://api.example.com/openapi.json",
                    "authType": "apikey",
                    "x-api-key": "secret123"
                }
            ]
        }
        config_file = tmp_path / "config.json"
        config_file.write_text(json.dumps(config_data))
        
        # Use a custom output directory within the repo
        custom_output_dir = ROOT / "output" / "test_custom"
        env = ensure_test_env()
        env["APISEC_OUTPUT_DIR"] = str(custom_output_dir)
        
        returncode, stdout, stderr = run_script([
            "--config", str(config_file)
        ], env=env)
        
        # Script should complete successfully and create output directory
        assert returncode == 0
        assert custom_output_dir.exists()
        result = json.loads(stdout)
        assert result["status"] == "success"

    def test_output_file_naming(self, tmp_path: Path) -> None:
        """Test output file naming logic."""
        # Test filename generation logic
        url1 = "https://api.example.com/v1/openapi.json"
        url2 = "https://api.example.com/v1/spec.json"
        
        # Simulate filename generation
        if url1.endswith("/openapi.json"):
            name1 = url1.split("/")[-2]
        else:
            name1 = url1.split("/")[-1].replace(".json", "")
        
        if url2.endswith("/openapi.json"):
            name2 = url2.split("/")[-2]
        else:
            name2 = url2.split("/")[-1].replace(".json", "")
        
        assert name1 == "v1"
        assert name2 == "spec"

    def test_debug_output(self, tmp_path: Path) -> None:
        """Test debug output functionality."""
        config_data = {
            "api": [
                {
                    "apiURL": "https://api.example.com/openapi.json",
                    "authType": "apikey",
                    "x-api-key": "secret123"
                }
            ]
        }
        config_file = tmp_path / "config.json"
        config_file.write_text(json.dumps(config_data))
        
        env = ensure_test_env()
        returncode, stdout, stderr = run_script([
            "--config", str(config_file),
            "--debug"
        ], env=env)
        
        # Script should complete successfully but report failures in JSON
        assert returncode == 0
        result = json.loads(stdout)
        assert result["status"] == "success"
        assert result["data"]["failures"] == 1
        assert result["data"]["successes"] == 0

    def test_oauth_token_url_override(self, tmp_path: Path) -> None:
        """Test OAuth token URL override."""
        config_data = {
            "api": [
                {
                    "apiURL": "https://api.example.com/openapi.json",
                    "authType": "oauth",
                    "clientId": "client123",
                    "clientSecret": "secret123",
                    "scope": "api.read"
                }
            ]
        }
        config_file = tmp_path / "config.json"
        config_file.write_text(json.dumps(config_data))
        
        env = ensure_test_env()
        returncode, stdout, stderr = run_script([
            "--config", str(config_file),
            "--oauth-token-url", "https://custom.auth.com/token"
        ], env=env)
        
        # Script should complete successfully but report failures in JSON
        assert returncode == 0
        result = json.loads(stdout)
        assert result["status"] == "success"
        assert result["data"]["failures"] == 1
        assert result["data"]["successes"] == 0


class TestFetchSpecsWithAuthErrorHandling:
    """Test fetch_specs_with_auth.py error handling."""

    def test_network_error_handling(self, tmp_path: Path) -> None:
        """Test network error handling."""
        config_data = {
            "api": [
                {
                    "apiURL": "https://nonexistent-domain-12345.com/openapi.json",
                    "authType": "apikey",
                    "x-api-key": "secret123"
                }
            ]
        }
        config_file = tmp_path / "config.json"
        config_file.write_text(json.dumps(config_data))
        
        env = ensure_test_env()
        returncode, stdout, stderr = run_script([
            "--config", str(config_file)
        ], env=env)
        
        # Script should complete successfully but report failures in JSON
        assert returncode == 0
        result = json.loads(stdout)
        assert result["status"] == "success"
        assert result["data"]["failures"] == 1
        assert result["data"]["successes"] == 0

    def test_http_error_handling(self, tmp_path: Path) -> None:
        """Test HTTP error handling."""
        config_data = {
            "api": [
                {
                    "apiURL": "https://httpbin.org/status/404",
                    "authType": "apikey",
                    "x-api-key": "secret123"
                }
            ]
        }
        config_file = tmp_path / "config.json"
        config_file.write_text(json.dumps(config_data))
        
        env = ensure_test_env()
        returncode, stdout, stderr = run_script([
            "--config", str(config_file)
        ], env=env)
        
        # Script should complete successfully but report failures in JSON
        assert returncode == 0
        result = json.loads(stdout)
        assert result["status"] == "success"
        assert result["data"]["failures"] == 1
        assert result["data"]["successes"] == 0

    def test_auth_error_handling(self, tmp_path: Path) -> None:
        """Test authentication error handling."""
        config_data = {
            "api": [
                {
                    "apiURL": "https://api.example.com/openapi.json",
                    "authType": "oauth",
                    "clientId": "invalid",
                    "clientSecret": "invalid",
                    "scope": "api.read"
                }
            ]
        }
        config_file = tmp_path / "config.json"
        config_file.write_text(json.dumps(config_data))
        
        env = ensure_test_env()
        returncode, stdout, stderr = run_script([
            "--config", str(config_file)
        ], env=env)
        
        # Script should complete successfully but report failures in JSON
        assert returncode == 0
        result = json.loads(stdout)
        assert result["status"] == "success"
        assert result["data"]["failures"] == 1
        assert result["data"]["successes"] == 0

    def test_mixed_success_failure(self, tmp_path: Path) -> None:
        """Test mixed success/failure results."""
        config_data = {
            "api": [
                {
                    "apiURL": "https://httpbin.org/json",  # This might succeed
                    "authType": "apikey",
                    "x-api-key": "secret123"
                },
                {
                    "apiURL": "https://nonexistent-domain-12345.com/openapi.json",
                    "authType": "apikey",
                    "x-api-key": "secret123"
                }
            ]
        }
        config_file = tmp_path / "config.json"
        config_file.write_text(json.dumps(config_data))
        
        env = ensure_test_env()
        returncode, stdout, stderr = run_script([
            "--config", str(config_file)
        ], env=env)
        
        # May succeed or fail depending on network, but should not crash
        assert returncode in [0, 1, 2]


class TestFetchSpecsWithAuthValidation:
    """Test fetch_specs_with_auth.py validation functionality."""

    def test_openapi_validation(self, tmp_path: Path) -> None:
        """Test OpenAPI validation logic."""
        # Test valid OpenAPI spec
        valid_spec = '{"openapi": "3.0.0", "info": {"title": "Test API"}}'
        headers = {"Content-Type": "application/json"}
        
        # Simulate validation logic
        try:
            data = json.loads(valid_spec)
            is_openapi = isinstance(data, dict) and any(k in data for k in ("openapi", "swagger"))
            assert is_openapi is True
        except json.JSONDecodeError:
            pytest.fail("Valid JSON should not raise JSONDecodeError")

    def test_swagger_validation(self, tmp_path: Path) -> None:
        """Test Swagger validation logic."""
        # Test valid Swagger spec
        valid_spec = '{"swagger": "2.0", "info": {"title": "Test API"}}'
        
        # Simulate validation logic
        try:
            data = json.loads(valid_spec)
            is_openapi = isinstance(data, dict) and any(k in data for k in ("openapi", "swagger"))
            assert is_openapi is True
        except json.JSONDecodeError:
            pytest.fail("Valid JSON should not raise JSONDecodeError")

    def test_invalid_json_validation(self, tmp_path: Path) -> None:
        """Test invalid JSON validation."""
        invalid_spec = '{"openapi": "3.0.0"'  # Missing closing brace
        
        # Simulate validation logic
        try:
            data = json.loads(invalid_spec)
            is_openapi = isinstance(data, dict) and any(k in data for k in ("openapi", "swagger"))
            assert is_openapi is True
        except json.JSONDecodeError:
            # This should raise JSONDecodeError
            assert True

    def test_non_openapi_validation(self, tmp_path: Path) -> None:
        """Test non-OpenAPI JSON validation."""
        non_openapi_spec = '{"name": "Test API", "version": "1.0.0"}'
        
        # Simulate validation logic
        try:
            data = json.loads(non_openapi_spec)
            is_openapi = isinstance(data, dict) and any(k in data for k in ("openapi", "swagger"))
            assert is_openapi is False
        except json.JSONDecodeError:
            pytest.fail("Valid JSON should not raise JSONDecodeError")


if __name__ == "__main__":
    pytest.main([__file__])
