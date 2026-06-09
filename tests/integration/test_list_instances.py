#!/usr/bin/env python3
"""Integration tests for list_instances.py script."""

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
    full_cmd = ["uv", "run", "python", str(SCRIPTS / "list_instances.py")] + cmd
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


class TestListInstancesCLI:
    """Test CLI interactions for list_instances.py."""

    def test_help_output(self) -> None:
        """Test that help output is displayed correctly."""
        returncode, stdout, stderr = run_script(["--help"])
        
        assert returncode == 0
        assert "list_instances" in stdout
        assert "--all" in stdout
        assert "--app-id" in stdout
        assert "--format" in stdout

    def test_missing_required_args(self) -> None:
        """Test that missing required arguments cause error."""
        returncode, stdout, stderr = run_script([])
        
        assert returncode != 0
        assert "error" in stderr.lower() or "required" in stderr.lower()

    def test_conflicting_args(self) -> None:
        """Test that conflicting arguments (--all and --app-id) cause error."""
        returncode, stdout, stderr = run_script(["--all", "--app-id", "test-app"])
        
        assert returncode != 0
        assert "error" in stderr.lower() or "conflict" in stderr.lower()

    def test_invalid_format(self) -> None:
        """Test that invalid format option causes error."""
        returncode, stdout, stderr = run_script(["--app-id", "test-app", "--format", "invalid"])
        
        assert returncode != 0
        assert "error" in stderr.lower() or "invalid" in stderr.lower()


class TestListInstancesWithInvalidToken:
    """Test list_instances.py with invalid API token."""

    def test_list_instances_app_id_with_invalid_token(self) -> None:
        """Test listing instances for specific app with invalid token."""
        env = ensure_test_env()
        env["APISEC_API_TOKEN"] = "invalid-token"
        
        returncode, stdout, stderr = run_script(["--app-id", "app-123"], env=env)
        
        # Should fail due to invalid token
        assert returncode != 0
        
        # Should output JSON error envelope
        try:
            output_data = json.loads(stdout)
            assert output_data["script"] == "list_instances"
            assert output_data["status"] == "error"
        except json.JSONDecodeError:
            # If not JSON, should have error in stderr
            assert "error" in stderr.lower() or "failed" in stderr.lower()

    def test_list_instances_all_with_invalid_token(self) -> None:
        """Test listing all instances with invalid token."""
        env = ensure_test_env()
        env["APISEC_API_TOKEN"] = "invalid-token"
        
        returncode, stdout, stderr = run_script(["--all"], env=env)
        
        # Should fail due to invalid token
        assert returncode != 0
        
        # Should output JSON error envelope
        try:
            output_data = json.loads(stdout)
            assert output_data["script"] == "list_instances"
            assert output_data["status"] == "error"
        except json.JSONDecodeError:
            # If not JSON, should have error in stderr
            assert "error" in stderr.lower() or "failed" in stderr.lower()

    def test_list_instances_table_format_with_invalid_token(self) -> None:
        """Test table format with invalid token."""
        env = ensure_test_env()
        env["APISEC_API_TOKEN"] = "invalid-token"
        
        returncode, stdout, stderr = run_script(["--app-id", "app-123", "--format", "table"], env=env)
        
        # Should fail due to invalid token
        assert returncode != 0
        
        # Table format should show error in stdout, not JSON
        assert "error" in stdout.lower() or "failed" in stdout.lower()

    def test_list_instances_verbose_mode_with_invalid_token(self) -> None:
        """Test verbose mode with invalid token."""
        env = ensure_test_env()
        env["APISEC_API_TOKEN"] = "invalid-token"
        
        returncode, stdout, stderr = run_script(["--app-id", "app-123", "--verbose"], env=env)
        
        # Should fail due to invalid token, but verbose flag should be processed
        assert returncode != 0

    def test_list_instances_output_dir_parameter(self) -> None:
        """Test output-dir parameter with invalid token."""
        env = ensure_test_env()
        env["APISEC_API_TOKEN"] = "invalid-token"
        
        returncode, stdout, stderr = run_script(["--app-id", "app-123", "--output-dir", "/tmp"], env=env)
        
        # Should fail due to invalid token, but output-dir should be processed
        assert returncode != 0

    def test_list_instances_force_parameter(self) -> None:
        """Test force parameter with invalid token."""
        env = ensure_test_env()
        env["APISEC_API_TOKEN"] = "invalid-token"
        
        returncode, stdout, stderr = run_script(["--app-id", "app-123", "--force"], env=env)
        
        # Should fail due to invalid token, but force flag should be processed
        assert returncode != 0


class TestListInstancesJSONOutput:
    """Test JSON output format validation."""

    def test_json_output_structure_with_invalid_token(self) -> None:
        """Test that JSON output has correct structure when it fails."""
        env = ensure_test_env()
        env["APISEC_API_TOKEN"] = "invalid-token"
        
        returncode, stdout, stderr = run_script(["--app-id", "app-123"], env=env)
        
        # Should output JSON even on failure
        try:
            output_data = json.loads(stdout)
            assert "script" in output_data
            assert "version" in output_data
            assert "timestamp" in output_data
            assert "request_id" in output_data
            assert "status" in output_data
            assert output_data["script"] == "list_instances"
        except json.JSONDecodeError:
            pytest.fail("Output should be valid JSON even on error")

    def test_json_output_error_structure(self) -> None:
        """Test that JSON error output has correct structure."""
        env = ensure_test_env()
        env["APISEC_API_TOKEN"] = "invalid-token"
        
        returncode, stdout, stderr = run_script(["--app-id", "app-123"], env=env)
        
        try:
            output_data = json.loads(stdout)
            if output_data["status"] == "error":
                assert "error" in output_data
                assert "code" in output_data["error"]
                assert "message" in output_data["error"]
        except json.JSONDecodeError:
            pytest.fail("Error output should be valid JSON")


if __name__ == "__main__":
    pytest.main([__file__])
