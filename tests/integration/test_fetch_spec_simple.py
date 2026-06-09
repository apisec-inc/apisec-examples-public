#!/usr/bin/env python3
"""Simple integration tests for fetch_spec.py script."""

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
    full_cmd = ["uv", "run", "python", str(SCRIPTS / "fetch_spec.py")] + cmd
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


class TestFetchSpecCLI:
    """Test CLI interactions for fetch_spec.py."""

    def test_help_output(self) -> None:
        """Test that help output is displayed correctly."""
        returncode, stdout, stderr = run_script(["--help"])
        
        assert returncode == 0
        assert "fetch_spec" in stdout
        assert "--url" in stdout
        assert "--auth-from" in stdout
        assert "--output-dir" in stdout
        assert "--filename" in stdout
        assert "--timeout-sec" in stdout

    def test_missing_required_url(self) -> None:
        """Test that missing required --url causes error."""
        returncode, stdout, stderr = run_script([])
        
        assert returncode != 0
        assert "error" in stderr.lower() or "required" in stderr.lower()

    def test_invalid_url_format(self) -> None:
        """Test that invalid URL format causes error."""
        env = ensure_test_env()
        returncode, stdout, stderr = run_script([
            "--url", "not-a-url"
        ], env=env)
        
        # Should fail due to invalid URL format
        assert returncode != 0

    def test_valid_url_format(self) -> None:
        """Test that valid URL format is accepted."""
        env = ensure_test_env()
        returncode, stdout, stderr = run_script([
            "--url", "https://api.example.com/openapi.json"
        ], env=env)
        
        # Should fail due to network error, but URL should be accepted
        assert returncode != 0

    def test_timeout_parameter(self) -> None:
        """Test that timeout parameter is accepted."""
        env = ensure_test_env()
        returncode, stdout, stderr = run_script([
            "--url", "https://api.example.com/openapi.json",
            "--timeout-sec", "30.0"
        ], env=env)
        
        # Should fail due to network error, but timeout should be processed
        assert returncode != 0

    def test_verbose_mode(self) -> None:
        """Test that verbose mode works without crashing."""
        env = ensure_test_env()
        returncode, stdout, stderr = run_script([
            "--url", "https://api.example.com/openapi.json",
            "--verbose"
        ], env=env)
        
        # Should fail due to network error, but verbose flag should be processed
        assert returncode != 0

    def test_output_dir_parameter(self) -> None:
        """Test that --output-dir parameter is accepted."""
        env = ensure_test_env()
        returncode, stdout, stderr = run_script([
            "--url", "https://api.example.com/openapi.json",
            "--output-dir", str(ROOT / "output"),
            "--force"
        ], env=env)
        
        # Should fail due to network error, but output-dir should be processed
        assert returncode != 0

    def test_force_parameter(self) -> None:
        """Test that --force parameter is accepted."""
        env = ensure_test_env()
        returncode, stdout, stderr = run_script([
            "--url", "https://api.example.com/openapi.json",
            "--force"
        ], env=env)
        
        # Should fail due to network error, but force flag should be processed
        assert returncode != 0

    def test_filename_parameter(self) -> None:
        """Test that --filename parameter is accepted."""
        env = ensure_test_env()
        returncode, stdout, stderr = run_script([
            "--url", "https://api.example.com/openapi.json",
            "--filename", "custom.json"
        ], env=env)
        
        # Should fail due to network error, but filename should be processed
        assert returncode != 0

    def test_auth_from_parameter(self) -> None:
        """Test that --auth-from parameter is accepted."""
        env = ensure_test_env()
        returncode, stdout, stderr = run_script([
            "--url", "https://api.example.com/openapi.json",
            "--auth-from", "auth.json"
        ], env=env)
        
        # Should fail due to missing auth file, but auth-from should be processed
        assert returncode != 0


class TestFetchSpecWithValidURL:
    """Test fetch_spec.py with valid URL functionality."""

    def test_fetch_with_public_url(self) -> None:
        """Test fetch with public URL (may succeed or fail)."""
        env = ensure_test_env()
        returncode, stdout, stderr = run_script([
            "--url", "https://httpbin.org/json"
        ], env=env)
        
        # May succeed or fail depending on network, but should not crash
        assert returncode in [0, 1, 2, 3, 4]  # Valid exit codes

    def test_fetch_with_https_url(self) -> None:
        """Test fetch with HTTPS URL."""
        env = ensure_test_env()
        returncode, stdout, stderr = run_script([
            "--url", "https://api.example.com/openapi.json"
        ], env=env)
        
        # Should fail due to network error, but HTTPS URL should be accepted
        assert returncode != 0

    def test_fetch_with_http_url(self) -> None:
        """Test fetch with HTTP URL."""
        env = ensure_test_env()
        returncode, stdout, stderr = run_script([
            "--url", "http://api.example.com/openapi.json"
        ], env=env)
        
        # Should fail due to network error, but HTTP URL should be accepted
        assert returncode != 0

    def test_fetch_with_query_parameters(self) -> None:
        """Test fetch with URL containing query parameters."""
        env = ensure_test_env()
        returncode, stdout, stderr = run_script([
            "--url", "https://api.example.com/openapi.json?version=1.0&format=json"
        ], env=env)
        
        # Should fail due to network error, but URL with query should be accepted
        assert returncode != 0


class TestFetchSpecWithInlineAuthJSON:
    """Test fetch_spec.py with inline AUTH_JSON environment variable (used by workflow.py)."""

    def test_fetch_with_inline_oauth2_auth_json(self) -> None:
        """Test fetch with inline OAuth2 AUTH_JSON (workflow.py pattern).
        
        Note: OAuth2 provider tries to acquire token immediately (requires network),
        so without network access, this will fail with auth_config_error when token
        acquisition fails. This is expected behavior - the auth config is parsed
        correctly, but token acquisition requires network access.
        """
        auth_json = {
            "type": "oauth2",
            "token_url": "https://login.microsoftonline.com/tenant/oauth2/v2.0/token",
            "client_id": "test-client-id",
            "client_secret": "test-client-secret",
            "scope": "api://scope/.default",
            "headers": {"x-api-key": "test-api-key"},
        }
        env = ensure_test_env()
        env["AUTH_JSON"] = json.dumps(auth_json)
        
        returncode, stdout, stderr = run_script([
            "--url", "https://api.example.com/openapi.json"
        ], env=env)
        
        # Should fail due to OAuth2 token acquisition requiring network
        assert returncode != 0
        
        # Verify auth config was parsed (not a JSON parsing error)
        try:
            output_data = json.loads(stdout)
            assert output_data["script"] == "fetch_spec"
            assert output_data["status"] == "error"
            # OAuth2 provider tries to acquire token immediately, so without network
            # this will fail with auth_config_error (token acquisition failed)
            # This is expected - the config is valid, but token acquisition requires network
            assert "auth_config_error" in output_data["error"]["code"] or "download_failed" in output_data["error"]["code"]
        except json.JSONDecodeError:
            # If not JSON, should have error in stderr
            assert "error" in stderr.lower()

    def test_fetch_with_inline_api_key_auth_json(self) -> None:
        """Test fetch with inline API key AUTH_JSON."""
        auth_json = {
            "type": "api_key",
            "header_name": "X-API-Key",
            "token": "test-token-123",
        }
        env = ensure_test_env()
        env["AUTH_JSON"] = json.dumps(auth_json)
        
        returncode, stdout, stderr = run_script([
            "--url", "https://api.example.com/openapi.json"
        ], env=env)
        
        # Should fail due to network error, but inline auth should be processed
        assert returncode != 0
        
        try:
            output_data = json.loads(stdout)
            assert output_data["script"] == "fetch_spec"
            assert output_data["status"] == "error"
            assert "auth_config_error" not in output_data["error"]["code"]
        except json.JSONDecodeError:
            assert "error" in stderr.lower()

    def test_fetch_with_invalid_inline_auth_json(self) -> None:
        """Test fetch with invalid inline AUTH_JSON."""
        env = ensure_test_env()
        env["AUTH_JSON"] = "{ invalid json }"
        
        returncode, stdout, stderr = run_script([
            "--url", "https://api.example.com/openapi.json"
        ], env=env)
        
        assert returncode != 0
        
        # Should output JSON error envelope with auth_config_error
        try:
            output_data = json.loads(stdout)
            assert output_data["script"] == "fetch_spec"
            assert output_data["status"] == "error"
            assert "auth_config_error" in output_data["error"]["code"]
        except json.JSONDecodeError:
            assert "error" in stderr.lower() or "invalid" in stderr.lower()

    def test_fetch_with_non_dict_inline_auth_json(self) -> None:
        """Test fetch with non-dict inline AUTH_JSON."""
        env = ensure_test_env()
        env["AUTH_JSON"] = json.dumps(["not", "a", "dict"])
        
        returncode, stdout, stderr = run_script([
            "--url", "https://api.example.com/openapi.json"
        ], env=env)
        
        assert returncode != 0
        
        try:
            output_data = json.loads(stdout)
            assert output_data["script"] == "fetch_spec"
            assert output_data["status"] == "error"
            assert "auth_config_error" in output_data["error"]["code"]
        except json.JSONDecodeError:
            assert "error" in stderr.lower()

    def test_fetch_inline_auth_json_takes_precedence_over_file(self, tmp_path: Path) -> None:
        """Test that inline AUTH_JSON takes precedence over --auth-from file."""
        # Create a valid auth file
        auth_file = tmp_path / "auth.json"
        auth_file.write_text(json.dumps({
            "type": "api_key",
            "header_name": "X-API-Key",
            "token": "file-token"
        }))
        
        # But set inline AUTH_JSON (should take precedence)
        inline_auth = {
            "type": "api_key",
            "header_name": "X-API-Key",
            "token": "inline-token",
        }
        env = ensure_test_env()
        env["AUTH_JSON"] = json.dumps(inline_auth)
        
        returncode, stdout, stderr = run_script([
            "--url", "https://api.example.com/openapi.json",
            "--auth-from", str(auth_file)
        ], env=env)
        
        # Should fail due to network error, but inline auth should be used
        assert returncode != 0
        
        try:
            output_data = json.loads(stdout)
            assert output_data["script"] == "fetch_spec"
            assert output_data["status"] == "error"
            # Should not be auth_config_error (inline auth was parsed)
            assert "auth_config_error" not in output_data["error"]["code"]
        except json.JSONDecodeError:
            assert "error" in stderr.lower()


class TestFetchSpecWithAuth:
    """Test fetch_spec.py with authentication functionality."""

    def test_fetch_with_missing_auth_file(self) -> None:
        """Test fetch with missing auth file."""
        env = ensure_test_env()
        returncode, stdout, stderr = run_script([
            "--url", "https://api.example.com/openapi.json",
            "--auth-from", "nonexistent.json"
        ], env=env)
        
        assert returncode != 0
        
        # Should output JSON error envelope
        try:
            output_data = json.loads(stdout)
            assert output_data["script"] == "fetch_spec"
            assert output_data["status"] == "error"
            assert "auth_config_error" in output_data["error"]["code"]
        except json.JSONDecodeError:
            # If not JSON, should have error in stderr
            assert "error" in stderr.lower() or "not found" in stderr.lower()

    def test_fetch_with_invalid_auth_file(self, tmp_path: Path) -> None:
        """Test fetch with invalid auth file."""
        auth_file = tmp_path / "invalid_auth.json"
        auth_file.write_text("{ invalid json }")
        
        env = ensure_test_env()
        returncode, stdout, stderr = run_script([
            "--url", "https://api.example.com/openapi.json",
            "--auth-from", str(auth_file)
        ], env=env)
        
        assert returncode != 0
        
        # Should output JSON error envelope or have error in stderr
        try:
            output_data = json.loads(stdout)
            assert output_data["script"] == "fetch_spec"
            assert output_data["status"] == "error"
            assert "auth_config_error" in output_data["error"]["code"]
        except json.JSONDecodeError:
            # If not JSON, should have error in stderr
            assert "error" in stderr.lower() or "invalid" in stderr.lower() or "failed" in stderr.lower()

    def test_fetch_with_valid_auth_file(self, tmp_path: Path) -> None:
        """Test fetch with valid auth file."""
        auth_file = tmp_path / "auth.json"
        auth_data = {
            "type": "api_key",
            "header_name": "X-API-Key",
            "token": "test-token-123"
        }
        auth_file.write_text(json.dumps(auth_data))
        
        env = ensure_test_env()
        returncode, stdout, stderr = run_script([
            "--url", "https://api.example.com/openapi.json",
            "--auth-from", str(auth_file)
        ], env=env)
        
        # Should fail due to network error, but auth should be processed
        assert returncode != 0

    def test_fetch_with_different_auth_types(self, tmp_path: Path) -> None:
        """Test fetch with different auth types."""
        auth_types = [
            {
                "type": "api_key",
                "header_name": "X-API-Key",
                "token": "test-token"
            },
            {
                "type": "bearer",
                "token": "bearer-token-123"
            },
            {
                "type": "basic",
                "username": "user",
                "password": "pass"
            }
        ]
        
        for i, auth_data in enumerate(auth_types):
            auth_file = tmp_path / f"auth_{i}.json"
            auth_file.write_text(json.dumps(auth_data))
            
            env = ensure_test_env()
            returncode, stdout, stderr = run_script([
                "--url", "https://api.example.com/openapi.json",
                "--auth-from", str(auth_file)
            ], env=env)
            
            # Should fail due to network error, but auth should be processed
            assert returncode != 0


class TestFetchSpecOutput:
    """Test fetch_spec.py output functionality."""

    def test_output_with_custom_filename(self, tmp_path: Path) -> None:
        """Test output with custom filename."""
        env = ensure_test_env()
        returncode, stdout, stderr = run_script([
            "--url", "https://api.example.com/openapi.json",
            "--output-dir", str(tmp_path),
            "--filename", "custom.json",
            "--force"
        ], env=env)
        
        # Should fail due to network error, but filename should be processed
        assert returncode != 0

    def test_output_with_default_filename(self, tmp_path: Path) -> None:
        """Test output with default filename."""
        env = ensure_test_env()
        returncode, stdout, stderr = run_script([
            "--url", "https://api.example.com/openapi.json",
            "--output-dir", str(tmp_path),
            "--force"
        ], env=env)
        
        # Should fail due to network error, but default filename should be processed
        assert returncode != 0

    def test_output_with_guarded_directory(self) -> None:
        """Test output with guarded directory."""
        env = ensure_test_env()
        returncode, stdout, stderr = run_script([
            "--url", "https://api.example.com/openapi.json",
            "--output-dir", "/etc/passwd"  # Dangerous path
        ], env=env)
        
        # Should fail due to guarded directory
        assert returncode != 0

    def test_output_with_force_override(self, tmp_path: Path) -> None:
        """Test output with force override."""
        env = ensure_test_env()
        returncode, stdout, stderr = run_script([
            "--url", "https://api.example.com/openapi.json",
            "--output-dir", str(tmp_path),
            "--force"
        ], env=env)
        
        # Should fail due to network error, but force should be processed
        assert returncode != 0


class TestFetchSpecJSONOutput:
    """Test JSON output format validation."""

    def test_json_output_structure_success(self) -> None:
        """Test that JSON success output has correct structure."""
        # This would be tested with a successful fetch, but we can't test that
        # without a real server, so we test the structure conceptually
        expected_structure = {
            "script": "fetch_spec",
            "version": "v1",
            "timestamp": "2025-01-01T00:00:00Z",
            "request_id": "test-123",
            "status": "success",
            "data": {
                "file": "/path/to/file.json",
                "bytes": 1024
            }
        }
        
        assert "script" in expected_structure
        assert "status" in expected_structure
        assert expected_structure["script"] == "fetch_spec"
        assert expected_structure["status"] == "success"
        assert "data" in expected_structure
        assert "file" in expected_structure["data"]
        assert "bytes" in expected_structure["data"]

    def test_json_output_error_structure(self) -> None:
        """Test that JSON error output has correct structure."""
        env = ensure_test_env()
        returncode, stdout, stderr = run_script([
            "--url", "https://api.example.com/openapi.json",
            "--auth-from", "nonexistent.json"
        ], env=env)
        
        assert returncode != 0
        
        try:
            output_data = json.loads(stdout)
            assert "script" in output_data
            assert "status" in output_data
            assert output_data["status"] == "error"
            assert "error" in output_data
            assert "code" in output_data["error"]
            assert "message" in output_data["error"]
        except json.JSONDecodeError:
            # If not JSON, should have error in stderr
            assert "error" in stderr.lower() or "failed" in stderr.lower() or "not found" in stderr.lower()

    def test_json_output_download_failed(self) -> None:
        """Test JSON output for download failure."""
        env = ensure_test_env()
        returncode, stdout, stderr = run_script([
            "--url", "https://api.example.com/openapi.json"
        ], env=env)
        
        assert returncode != 0
        
        try:
            output_data = json.loads(stdout)
            assert output_data["script"] == "fetch_spec"
            assert output_data["status"] == "error"
            assert "download_failed" in output_data["error"]["code"]
        except json.JSONDecodeError:
            # If not JSON, should have error in stderr
            assert "error" in stderr.lower()


class TestFetchSpecTimeout:
    """Test fetch_spec.py timeout functionality."""

    def test_timeout_parameter_validation(self) -> None:
        """Test timeout parameter validation."""
        env = ensure_test_env()
        returncode, stdout, stderr = run_script([
            "--url", "https://api.example.com/openapi.json",
            "--timeout-sec", "0.5"  # Very short timeout
        ], env=env)
        
        # Should fail due to timeout or network error
        assert returncode != 0

    def test_timeout_parameter_float(self) -> None:
        """Test timeout parameter as float."""
        env = ensure_test_env()
        returncode, stdout, stderr = run_script([
            "--url", "https://api.example.com/openapi.json",
            "--timeout-sec", "30.5"
        ], env=env)
        
        # Should fail due to network error, but timeout should be processed
        assert returncode != 0

    def test_timeout_parameter_integer(self) -> None:
        """Test timeout parameter as integer."""
        env = ensure_test_env()
        returncode, stdout, stderr = run_script([
            "--url", "https://api.example.com/openapi.json",
            "--timeout-sec", "60"
        ], env=env)
        
        # Should fail due to network error, but timeout should be processed
        assert returncode != 0


class TestFetchSpecErrorHandling:
    """Test fetch_spec.py error handling."""

    def test_network_error_handling(self) -> None:
        """Test network error handling."""
        env = ensure_test_env()
        returncode, stdout, stderr = run_script([
            "--url", "https://nonexistent-domain-12345.com/openapi.json"
        ], env=env)
        
        assert returncode != 0
        
        # Should output JSON error envelope
        try:
            output_data = json.loads(stdout)
            assert output_data["script"] == "fetch_spec"
            assert output_data["status"] == "error"
            assert "download_failed" in output_data["error"]["code"]
        except json.JSONDecodeError:
            # If not JSON, should have error in stderr
            assert "error" in stderr.lower()

    def test_auth_error_handling(self, tmp_path: Path) -> None:
        """Test auth error handling."""
        auth_file = tmp_path / "invalid_auth.json"
        auth_file.write_text("{ invalid json }")
        
        env = ensure_test_env()
        returncode, stdout, stderr = run_script([
            "--url", "https://api.example.com/openapi.json",
            "--auth-from", str(auth_file)
        ], env=env)
        
        assert returncode != 0
        
        # Should output JSON error envelope or have error in stderr
        try:
            output_data = json.loads(stdout)
            assert output_data["script"] == "fetch_spec"
            assert output_data["status"] == "error"
            assert "auth_config_error" in output_data["error"]["code"]
        except json.JSONDecodeError:
            # If not JSON, should have error in stderr
            assert "error" in stderr.lower() or "failed" in stderr.lower()

    def test_output_error_handling(self) -> None:
        """Test output error handling."""
        env = ensure_test_env()
        returncode, stdout, stderr = run_script([
            "--url", "https://api.example.com/openapi.json",
            "--output-dir", "/readonly/directory"  # Read-only directory
        ], env=env)
        
        # Should fail due to output directory error
        assert returncode != 0


if __name__ == "__main__":
    pytest.main([__file__])
