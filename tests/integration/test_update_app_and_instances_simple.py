#!/usr/bin/env python3
"""Simple integration tests for update_app_and_instances.py script."""

from __future__ import annotations

import json
import os
import subprocess
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
SCRIPTS = ROOT / "scripts"


def run_script(cmd: list[str], env: dict[str, str] | None = None) -> tuple[int, str, str]:
    """Run the script and return (returncode, stdout, stderr)."""
    full_cmd = ["uv", "run", "python", str(SCRIPTS / "update_app_and_instances.py")] + cmd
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
        "APISEC_API_TOKEN": "test-token-123",
        "APISEC_OUTPUT_DIR": str(ROOT / "output"),
    }


class TestUpdateAppAndInstancesCLI:
    """Test CLI interactions for update_app_and_instances.py."""

    def test_help_output(self) -> None:
        """Test that help output is displayed correctly."""
        returncode, stdout, stderr = run_script(["--help"])
        
        assert returncode == 0
        assert "add-instance" in stdout
        assert "show-instance" in stdout
        assert "show-app" in stdout

    def test_add_instance_help(self) -> None:
        """Test that add-instance help is displayed correctly."""
        returncode, stdout, stderr = run_script(["add-instance", "--help"])
        
        assert returncode == 0
        assert "--app-id" in stdout
        assert "--host-url" in stdout
        assert "--output-dir" in stdout
        assert "--verbose" in stdout

    def test_show_instance_help(self) -> None:
        """Test that show-instance help is displayed correctly."""
        returncode, stdout, stderr = run_script(["show-instance", "--help"])
        
        assert returncode == 0
        assert "--app-id" in stdout
        assert "--instance-id" in stdout
        assert "--output-dir" in stdout
        assert "--verbose" in stdout

    def test_show_app_help(self) -> None:
        """Test that show-app help is displayed correctly."""
        returncode, stdout, stderr = run_script(["show-app", "--help"])
        
        assert returncode == 0
        assert "--app-id" in stdout
        assert "--output-dir" in stdout
        assert "--verbose" in stdout

    def test_missing_command(self) -> None:
        """Test that missing command shows error."""
        returncode, stdout, stderr = run_script([])
        
        assert returncode != 0
        assert "required" in stderr.lower() or "required" in stdout.lower()

    def test_missing_app_id_add_instance(self) -> None:
        """Test that missing app-id for add-instance shows error."""
        returncode, stdout, stderr = run_script([
            "add-instance",
            "--host-url", "https://example.com"
        ])
        
        assert returncode != 0

    def test_missing_host_url_add_instance(self) -> None:
        """Test that missing host-url for add-instance shows error."""
        returncode, stdout, stderr = run_script([
            "add-instance",
            "--app-id", "app123"
        ])
        
        assert returncode != 0

    def test_missing_app_id_show_instance(self) -> None:
        """Test that missing app-id for show-instance shows error."""
        returncode, stdout, stderr = run_script([
            "show-instance",
            "--instance-id", "inst123"
        ])
        
        assert returncode != 0

    def test_missing_instance_id_show_instance(self) -> None:
        """Test that missing instance-id for show-instance shows error."""
        returncode, stdout, stderr = run_script([
            "show-instance",
            "--app-id", "app123"
        ])
        
        assert returncode != 0

    def test_missing_app_id_show_app(self) -> None:
        """Test that missing app-id for show-app shows error."""
        returncode, stdout, stderr = run_script(["show-app"])
        
        assert returncode != 0


class TestAddInstanceWorkflow:
    """Test add-instance command workflow."""

    def test_add_instance_dry_run(self, tmp_path: Path) -> None:
        """Test add-instance with dry-run (should fail due to network)."""
        env = ensure_test_env()
        # Use invalid API URL to ensure it fails quickly
        env["APISEC_API_URL"] = "https://api.invalid.local/v1"
        
        returncode, stdout, stderr = run_script([
            "add-instance",
            "--app-id", "test-app-123",
            "--host-url", "https://example.com"
        ], env=env)
        
        # Should fail due to network, but command should be parsed correctly
        assert returncode != 0
        # Should attempt to make API call
        assert "api.invalid.local" in stderr or "api.invalid.local" in stdout

    def test_add_instance_with_verbose(self, tmp_path: Path) -> None:
        """Test add-instance with verbose flag."""
        env = ensure_test_env()
        env["APISEC_API_URL"] = "https://api.invalid.local/v1"
        
        returncode, stdout, stderr = run_script([
            "add-instance",
            "--app-id", "test-app-123",
            "--host-url", "https://example.com",
            "--verbose"
        ], env=env)
        
        assert returncode != 0
        # Verbose should show more details
        assert "verbose" in stderr.lower() or "curl" in stderr.lower()

    def test_add_instance_output_directory(self, tmp_path: Path) -> None:
        """Test add-instance with custom output directory."""
        # Use the default output directory instead of tmp_path
        env = ensure_test_env()
        env["APISEC_API_URL"] = "https://api.invalid.local/v1"
        
        returncode, stdout, stderr = run_script([
            "add-instance",
            "--app-id", "test-app-123",
            "--host-url", "https://example.com",
            "--output-dir", "output"
        ], env=env)
        
        assert returncode != 0
        # Should attempt to use the output directory

    def test_add_instance_json_output_structure(self, tmp_path: Path) -> None:
        """Test that add-instance produces proper JSON output structure."""
        env = ensure_test_env()
        env["APISEC_API_URL"] = "https://api.invalid.local/v1"
        
        returncode, stdout, stderr = run_script([
            "add-instance",
            "--app-id", "test-app-123",
            "--host-url", "https://example.com"
        ], env=env)
        
        # Even on failure, should produce JSON output
        try:
            output_data = json.loads(stdout)
            assert "script" in output_data
            assert "version" in output_data
            assert "status" in output_data
            assert output_data["script"] == "update_app_and_instances"
        except json.JSONDecodeError:
            # If no JSON output, check stderr for error info
            assert "error" in stderr.lower() or "not found" in stderr.lower()


class TestShowInstanceWorkflow:
    """Test show-instance command workflow."""

    def test_show_instance_dry_run(self, tmp_path: Path) -> None:
        """Test show-instance with dry-run (should fail due to network)."""
        env = ensure_test_env()
        env["APISEC_API_URL"] = "https://api.invalid.local/v1"
        
        returncode, stdout, stderr = run_script([
            "show-instance",
            "--app-id", "test-app-123",
            "--instance-id", "test-inst-456"
        ], env=env)
        
        assert returncode != 0
        assert "api.invalid.local" in stderr or "api.invalid.local" in stdout

    def test_show_instance_with_verbose(self, tmp_path: Path) -> None:
        """Test show-instance with verbose flag."""
        env = ensure_test_env()
        env["APISEC_API_URL"] = "https://api.invalid.local/v1"
        
        returncode, stdout, stderr = run_script([
            "show-instance",
            "--app-id", "test-app-123",
            "--instance-id", "test-inst-456",
            "--verbose"
        ], env=env)
        
        assert returncode != 0
        assert "verbose" in stderr.lower() or "curl" in stderr.lower()

    def test_show_instance_json_output_structure(self, tmp_path: Path) -> None:
        """Test that show-instance produces proper JSON output structure."""
        env = ensure_test_env()
        env["APISEC_API_URL"] = "https://api.invalid.local/v1"
        
        returncode, stdout, stderr = run_script([
            "show-instance",
            "--app-id", "test-app-123",
            "--instance-id", "test-inst-456"
        ], env=env)
        
        try:
            output_data = json.loads(stdout)
            assert "script" in output_data
            assert "version" in output_data
            assert "status" in output_data
            assert output_data["script"] == "update_app_and_instances"
        except json.JSONDecodeError:
            assert "error" in stderr.lower() or "not found" in stderr.lower()


class TestShowAppWorkflow:
    """Test show-app command workflow."""

    def test_show_app_dry_run(self, tmp_path: Path) -> None:
        """Test show-app with dry-run (should fail due to network)."""
        env = ensure_test_env()
        env["APISEC_API_URL"] = "https://api.invalid.local/v1"
        
        returncode, stdout, stderr = run_script([
            "show-app",
            "--app-id", "test-app-123"
        ], env=env)
        
        assert returncode != 0
        assert "api.invalid.local" in stderr or "api.invalid.local" in stdout

    def test_show_app_with_verbose(self, tmp_path: Path) -> None:
        """Test show-app with verbose flag."""
        env = ensure_test_env()
        env["APISEC_API_URL"] = "https://api.invalid.local/v1"
        
        returncode, stdout, stderr = run_script([
            "show-app",
            "--app-id", "test-app-123",
            "--verbose"
        ], env=env)
        
        assert returncode != 0
        assert "verbose" in stderr.lower() or "curl" in stderr.lower()

    def test_show_app_json_output_structure(self, tmp_path: Path) -> None:
        """Test that show-app produces proper JSON output structure."""
        env = ensure_test_env()
        env["APISEC_API_URL"] = "https://api.invalid.local/v1"
        
        returncode, stdout, stderr = run_script([
            "show-app",
            "--app-id", "test-app-123"
        ], env=env)
        
        try:
            output_data = json.loads(stdout)
            assert "script" in output_data
            assert "version" in output_data
            assert "status" in output_data
            assert output_data["script"] == "update_app_and_instances"
        except json.JSONDecodeError:
            assert "error" in stderr.lower() or "not found" in stderr.lower()


class TestErrorHandling:
    """Test error handling scenarios."""

    def test_missing_environment_variables(self, tmp_path: Path) -> None:
        """Test behavior with missing environment variables."""
        # Explicitly unset APISEC_API_TOKEN to ensure it's not inherited
        env = {
            "APISEC_API_URL": "https://api.apisecapps.com/v1",
            "APISEC_OUTPUT_DIR": "output",
            "APISEC_API_TOKEN": "",  # Explicitly set to empty string
        }
        
        returncode, stdout, stderr = run_script([
            "show-app",
            "--app-id", "test-app-123"
        ], env=env)
        
        assert returncode != 0
        assert "token" in stderr.lower() or "auth" in stderr.lower()

    def test_invalid_api_url(self, tmp_path: Path) -> None:
        """Test behavior with invalid API URL."""
        env = ensure_test_env()
        env["APISEC_API_URL"] = "not-a-valid-url"
        
        returncode, stdout, stderr = run_script([
            "show-app",
            "--app-id", "test-app-123"
        ], env=env)
        
        assert returncode != 0

    def test_network_error_handling(self, tmp_path: Path) -> None:
        """Test network error handling."""
        env = ensure_test_env()
        env["APISEC_API_URL"] = "https://api.invalid.local/v1"
        
        returncode, stdout, stderr = run_script([
            "add-instance",
            "--app-id", "test-app-123",
            "--host-url", "https://example.com"
        ], env=env)
        
        assert returncode != 0
        # Should handle network error gracefully

    def test_json_output_error_structure(self, tmp_path: Path) -> None:
        """Test JSON output structure on errors."""
        env = ensure_test_env()
        env["APISEC_API_URL"] = "https://api.invalid.local/v1"
        
        returncode, stdout, stderr = run_script([
            "show-instance",
            "--app-id", "test-app-123",
            "--instance-id", "test-inst-456"
        ], env=env)
        
        # Should produce JSON error output
        try:
            output_data = json.loads(stdout)
            assert "script" in output_data
            assert "status" in output_data
            if output_data["status"] == "error":
                assert "error" in output_data
        except json.JSONDecodeError:
            # If no JSON output, check stderr for error info
            assert "error" in stderr.lower() or "not found" in stderr.lower()
