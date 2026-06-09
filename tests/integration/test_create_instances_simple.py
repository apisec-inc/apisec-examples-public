#!/usr/bin/env python3
"""Simple integration tests for create_instances.py script."""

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
    full_cmd = ["uv", "run", "python", str(SCRIPTS / "create_instances.py")] + cmd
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
        "APISEC_API_URL": "https://api.apisecapps.com/v1",
        "APISEC_API_TOKEN": "test-token-12345",
        "APISEC_OUTPUT_DIR": str(ROOT / "output"),
    }


class TestCreateInstancesCLI:
    """Test CLI interactions for create_instances.py."""

    def test_help_output(self) -> None:
        """Test that help output is displayed correctly."""
        returncode, stdout, stderr = run_script(["--help"])
        
        assert returncode == 0
        assert "create_instances" in stdout
        assert "--app-id" in stdout
        assert "--host-url" in stdout
        assert "--from-spec-file" in stdout
        assert "--from-spec-url" in stdout

    def test_missing_required_app_id(self) -> None:
        """Test that missing required --app-id causes error."""
        returncode, stdout, stderr = run_script([])
        
        assert returncode != 0
        assert "error" in stderr.lower() or "required" in stderr.lower()

    def test_app_id_without_host_urls(self) -> None:
        """Test that app-id without host URLs causes error."""
        env = ensure_test_env()
        returncode, stdout, stderr = run_script(["--app-id", "test-app"], env=env)
        
        assert returncode != 0
        
        # Should output JSON error envelope
        try:
            output_data = json.loads(stdout)
            assert output_data["script"] == "create_instances"
            assert output_data["status"] == "error"
            assert "no_host_urls" in output_data["error"]["code"]
        except json.JSONDecodeError:
            # If not JSON, should have error in stderr
            assert "error" in stderr.lower() or "no host" in stderr.lower()

    def test_dry_run_mode(self) -> None:
        """Test that dry-run mode works correctly."""
        env = ensure_test_env()
        returncode, stdout, stderr = run_script([
            "--app-id", "test-app",
            "--host-url", "https://api.example.com",
            "--dry-run"
        ], env=env)
        
        assert returncode == 0
        
        # Parse JSON output
        output_data = json.loads(stdout)
        assert output_data["script"] == "create_instances"
        assert output_data["status"] == "success"
        assert output_data["data"]["dry_run"] is True
        assert output_data["data"]["app_id"] == "test-app"
        assert "https://api.example.com" in output_data["data"]["host_urls"]

    def test_multiple_host_urls(self) -> None:
        """Test that multiple host URLs are accepted."""
        env = ensure_test_env()
        returncode, stdout, stderr = run_script([
            "--app-id", "test-app",
            "--host-url", "https://api1.example.com",
            "--host-url", "https://api2.example.com",
            "--dry-run"
        ], env=env)
        
        assert returncode == 0
        
        # Parse JSON output
        output_data = json.loads(stdout)
        assert output_data["data"]["dry_run"] is True
        assert len(output_data["data"]["host_urls"]) == 2
        assert "https://api1.example.com" in output_data["data"]["host_urls"]
        assert "https://api2.example.com" in output_data["data"]["host_urls"]

    def test_from_spec_file_not_found(self) -> None:
        """Test that non-existent spec file causes error."""
        env = ensure_test_env()
        returncode, stdout, stderr = run_script([
            "--app-id", "test-app",
            "--from-spec-file", "nonexistent.json"
        ], env=env)
        
        assert returncode != 0
        
        # Should output JSON error envelope
        try:
            output_data = json.loads(stdout)
            assert output_data["script"] == "create_instances"
            assert output_data["status"] == "error"
            assert "spec_not_found" in output_data["error"]["code"]
        except json.JSONDecodeError:
            # If not JSON, should have error in stderr
            assert "error" in stderr.lower() or "not found" in stderr.lower()

    def test_from_spec_url_not_implemented(self) -> None:
        """Test that --from-spec-url shows not implemented error."""
        env = ensure_test_env()
        returncode, stdout, stderr = run_script([
            "--app-id", "test-app",
            "--from-spec-url", "https://api.example.com/openapi.json"
        ], env=env)
        
        assert returncode != 0
        
        # Should output JSON error envelope
        try:
            output_data = json.loads(stdout)
            assert output_data["script"] == "create_instances"
            assert output_data["status"] == "error"
            assert "not_implemented" in output_data["error"]["code"]
        except json.JSONDecodeError:
            # If not JSON, should have error in stderr
            assert "error" in stderr.lower() or "not implemented" in stderr.lower()

    def test_verbose_mode(self) -> None:
        """Test that verbose mode works without crashing."""
        env = ensure_test_env()
        returncode, stdout, stderr = run_script([
            "--app-id", "test-app",
            "--host-url", "https://api.example.com",
            "--dry-run",
            "--verbose"
        ], env=env)
        
        assert returncode == 0

    def test_output_dir_parameter(self) -> None:
        """Test that --output-dir parameter is accepted."""
        env = ensure_test_env()
        returncode, stdout, stderr = run_script([
            "--app-id", "test-app",
            "--host-url", "https://api.example.com",
            "--dry-run",
            "--output-dir", str(ROOT / "output"),
            "--force"
        ], env=env)
        
        assert returncode == 0

    def test_force_parameter(self) -> None:
        """Test that --force parameter is accepted."""
        env = ensure_test_env()
        returncode, stdout, stderr = run_script([
            "--app-id", "test-app",
            "--host-url", "https://api.example.com",
            "--dry-run",
            "--force"
        ], env=env)
        
        assert returncode == 0

    def test_invalid_token_with_dry_run(self) -> None:
        """Test that dry-run works even with invalid token."""
        env = ensure_test_env()
        env["APISEC_API_TOKEN"] = "invalid-token"
        
        returncode, stdout, stderr = run_script([
            "--app-id", "test-app",
            "--host-url", "https://api.example.com",
            "--dry-run"
        ], env=env)
        
        # Dry-run should work regardless of token validity
        assert returncode == 0
        
        output_data = json.loads(stdout)
        assert output_data["data"]["dry_run"] is True


class TestCreateInstancesJSONOutput:
    """Test JSON output format validation."""

    def test_json_output_structure_dry_run(self) -> None:
        """Test that dry-run JSON output has correct structure."""
        env = ensure_test_env()
        returncode, stdout, stderr = run_script([
            "--app-id", "test-app",
            "--host-url", "https://api.example.com",
            "--dry-run"
        ], env=env)
        
        assert returncode == 0
        
        # Parse JSON output
        output_data = json.loads(stdout)
        assert "script" in output_data
        assert "version" in output_data
        assert "timestamp" in output_data
        assert "request_id" in output_data
        assert "status" in output_data
        assert output_data["script"] == "create_instances"
        assert output_data["status"] == "success"
        assert "data" in output_data
        assert output_data["data"]["dry_run"] is True

    def test_json_output_error_structure(self) -> None:
        """Test that JSON error output has correct structure."""
        env = ensure_test_env()
        returncode, stdout, stderr = run_script(["--app-id", "test-app"], env=env)
        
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
            pytest.fail("Error output should be valid JSON")

    def test_json_output_multiple_host_urls(self) -> None:
        """Test JSON output with multiple host URLs."""
        env = ensure_test_env()
        returncode, stdout, stderr = run_script([
            "--app-id", "test-app",
            "--host-url", "https://api1.example.com",
            "--host-url", "https://api2.example.com",
            "--dry-run"
        ], env=env)
        
        assert returncode == 0
        
        output_data = json.loads(stdout)
        assert output_data["data"]["instance_count"] == 2
        assert len(output_data["data"]["host_urls"]) == 2


class TestCreateInstancesWithSpecFile:
    """Test create_instances.py with spec file functionality."""

    def test_from_spec_file_with_valid_json(self, tmp_path: Path) -> None:
        """Test --from-spec-file with valid JSON spec."""
        # Create a temporary spec file
        spec_file = tmp_path / "openapi.json"
        spec_data = {
            "openapi": "3.0.0",
            "servers": [
                {"url": "https://api.example.com", "description": "Production"},
                {"url": "https://staging.example.com", "description": "Staging"}
            ]
        }
        spec_file.write_text(json.dumps(spec_data))
        
        env = ensure_test_env()
        returncode, stdout, stderr = run_script([
            "--app-id", "test-app",
            "--from-spec-file", str(spec_file),
            "--dry-run"
        ], env=env)
        
        assert returncode == 0
        
        output_data = json.loads(stdout)
        assert output_data["data"]["dry_run"] is True
        assert len(output_data["data"]["host_urls"]) == 2
        assert "https://api.example.com" in output_data["data"]["host_urls"]
        assert "https://staging.example.com" in output_data["data"]["host_urls"]

    def test_from_spec_file_with_empty_servers(self, tmp_path: Path) -> None:
        """Test --from-spec-file with empty servers array."""
        spec_file = tmp_path / "openapi.json"
        spec_data = {
            "openapi": "3.0.0",
            "servers": []
        }
        spec_file.write_text(json.dumps(spec_data))
        
        env = ensure_test_env()
        returncode, stdout, stderr = run_script([
            "--app-id", "test-app",
            "--from-spec-file", str(spec_file)
        ], env=env)
        
        assert returncode != 0
        
        # Should output JSON error envelope
        try:
            output_data = json.loads(stdout)
            assert output_data["script"] == "create_instances"
            assert output_data["status"] == "error"
            assert "no_host_urls" in output_data["error"]["code"]
        except json.JSONDecodeError:
            # If not JSON, should have error in stderr
            assert "error" in stderr.lower() or "no host" in stderr.lower()

    def test_from_spec_file_with_invalid_json(self, tmp_path: Path) -> None:
        """Test --from-spec-file with invalid JSON."""
        spec_file = tmp_path / "invalid.json"
        spec_file.write_text("{ invalid json }")
        
        env = ensure_test_env()
        returncode, stdout, stderr = run_script([
            "--app-id", "test-app",
            "--from-spec-file", str(spec_file)
        ], env=env)
        
        assert returncode != 0
        
        # Should output JSON error envelope
        try:
            output_data = json.loads(stdout)
            assert output_data["script"] == "create_instances"
            assert output_data["status"] == "error"
            assert "spec_parse_failed" in output_data["error"]["code"]
        except json.JSONDecodeError:
            # If not JSON, should have error in stderr
            assert "error" in stderr.lower() or "parse" in stderr.lower()

    def test_combine_spec_file_and_host_urls(self, tmp_path: Path) -> None:
        """Test combining --from-spec-file with --host-url."""
        spec_file = tmp_path / "openapi.json"
        spec_data = {
            "openapi": "3.0.0",
            "servers": [
                {"url": "https://api.example.com", "description": "Production"}
            ]
        }
        spec_file.write_text(json.dumps(spec_data))
        
        env = ensure_test_env()
        returncode, stdout, stderr = run_script([
            "--app-id", "test-app",
            "--from-spec-file", str(spec_file),
            "--host-url", "https://custom.example.com",
            "--dry-run"
        ], env=env)
        
        assert returncode == 0
        
        output_data = json.loads(stdout)
        assert output_data["data"]["dry_run"] is True
        assert len(output_data["data"]["host_urls"]) == 2
        assert "https://api.example.com" in output_data["data"]["host_urls"]
        assert "https://custom.example.com" in output_data["data"]["host_urls"]


if __name__ == "__main__":
    pytest.main([__file__])
