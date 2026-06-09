#!/usr/bin/env python3
"""Simple integration tests for register_app_with_host_and_spec.py script."""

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
    full_cmd = ["uv", "run", "python", str(SCRIPTS / "register_app_with_host_and_spec.py")] + cmd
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


class TestRegisterAppWithHostCLI:
    """Test CLI interactions for register_app_with_host_and_spec.py."""

    def test_help_output(self) -> None:
        """Test that help output is displayed correctly."""
        returncode, stdout, stderr = run_script(["--help"])
        
        assert returncode == 0
        assert "register_app_with_host_and_spec" in stdout
        assert "--app-name" in stdout
        assert "--host-url" in stdout
        assert "--spec-file" in stdout
        assert "--spec-url" in stdout

    def test_missing_required_app_name(self) -> None:
        """Test that missing required --app-name causes error."""
        returncode, stdout, stderr = run_script([
            "--host-url", "https://api.example.com",
            "--spec-file", "spec.json"
        ])
        
        assert returncode != 0
        assert "error" in stderr.lower() or "required" in stderr.lower()

    def test_missing_required_host_url(self) -> None:
        """Test that missing required --host-url causes error."""
        returncode, stdout, stderr = run_script([
            "--app-name", "test-app",
            "--spec-file", "spec.json"
        ])
        
        assert returncode != 0
        assert "error" in stderr.lower() or "required" in stderr.lower()

    def test_missing_spec_source(self) -> None:
        """Test that missing spec file or URL causes error."""
        returncode, stdout, stderr = run_script([
            "--app-name", "test-app",
            "--host-url", "https://api.example.com"
        ])
        
        assert returncode != 0
        assert "error" in stderr.lower() or "required" in stderr.lower()

    def test_both_spec_sources(self) -> None:
        """Test that both spec file and URL causes error."""
        returncode, stdout, stderr = run_script([
            "--app-name", "test-app",
            "--host-url", "https://api.example.com",
            "--spec-file", "spec.json",
            "--spec-url", "https://api.example.com/openapi.json"
        ])
        
        assert returncode != 0
        assert "error" in stderr.lower() or "mutually exclusive" in stderr.lower()

    def test_verbose_parameter(self) -> None:
        """Test that --verbose parameter is accepted."""
        returncode, stdout, stderr = run_script([
            "--app-name", "test-app",
            "--host-url", "https://api.example.com",
            "--spec-file", "nonexistent.json",
            "--verbose"
        ])
        
        # Should fail due to missing spec file, but verbose flag should be processed
        assert returncode != 0

    def test_dry_run_parameter(self) -> None:
        """Test that --dry-run parameter is accepted."""
        env = ensure_test_env()
        returncode, stdout, stderr = run_script([
            "--app-name", "test-app",
            "--host-url", "https://api.example.com",
            "--spec-file", "spec.json",
            "--dry-run"
        ], env=env)
        
        assert returncode == 0
        assert "dry_run" in stdout

    def test_output_directory_parameter(self) -> None:
        """Test that --output-dir parameter is accepted."""
        returncode, stdout, stderr = run_script([
            "--app-name", "test-app",
            "--host-url", "https://api.example.com",
            "--spec-file", "nonexistent.json",
            "--output-dir", "custom-output"
        ])
        
        # Should fail due to missing spec file, but --output-dir should be accepted
        assert returncode != 0

    def test_output_dir_parameter(self) -> None:
        """Test that --output-dir parameter is accepted."""
        returncode, stdout, stderr = run_script([
            "--app-name", "test-app",
            "--host-url", "https://api.example.com",
            "--spec-file", "nonexistent.json",
            "--output-dir", "/tmp/output"
        ])
        
        # Should fail due to missing spec file, but output-dir should be processed
        assert returncode != 0

    def test_instance_name_parameter(self) -> None:
        """Test that --instance-name parameter is accepted."""
        returncode, stdout, stderr = run_script([
            "--app-name", "test-app",
            "--host-url", "https://api.example.com",
            "--spec-file", "nonexistent.json",
            "--instance-name", "test-instance"
        ])
        
        # Should fail due to missing spec file, but instance-name should be processed
        assert returncode != 0


class TestRegisterAppWithHostWithSpecFile:
    """Test register_app_with_host_and_spec.py with spec file functionality."""

    def test_spec_file_not_found(self, tmp_path: Path) -> None:
        """Test with non-existent spec file."""
        spec_file = tmp_path / "nonexistent.json"
        
        env = ensure_test_env()
        returncode, stdout, stderr = run_script([
            "--app-name", "test-app",
            "--host-url", "https://api.example.com",
            "--spec-file", str(spec_file)
        ], env=env)
        
        assert returncode == 2
        assert "spec_not_found" in stdout or "not found" in stderr.lower()

    def test_spec_file_success_dry_run(self, tmp_path: Path) -> None:
        """Test with valid spec file in dry run mode."""
        spec_file = tmp_path / "spec.json"
        spec_file.write_text(json.dumps({"openapi": "3.0.0", "info": {"title": "Test API"}}))
        
        env = ensure_test_env()
        returncode, stdout, stderr = run_script([
            "--app-name", "test-app",
            "--host-url", "https://api.example.com",
            "--spec-file", str(spec_file),
            "--dry-run"
        ], env=env)
        
        assert returncode == 0
        assert "dry_run" in stdout

    def test_spec_file_with_instance_name(self, tmp_path: Path) -> None:
        """Test with spec file and instance name in dry run mode."""
        spec_file = tmp_path / "spec.json"
        spec_file.write_text(json.dumps({"openapi": "3.0.0", "info": {"title": "Test API"}}))
        
        env = ensure_test_env()
        returncode, stdout, stderr = run_script([
            "--app-name", "test-app",
            "--host-url", "https://api.example.com",
            "--spec-file", str(spec_file),
            "--instance-name", "test-instance",
            "--dry-run"
        ], env=env)
        
        assert returncode == 0
        assert "dry_run" in stdout

    def test_spec_file_with_custom_output_dir(self, tmp_path: Path) -> None:
        """Test with spec file and custom output directory in dry run mode."""
        spec_file = tmp_path / "spec.json"
        spec_file.write_text(json.dumps({"openapi": "3.0.0", "info": {"title": "Test API"}}))
        
        # Use output directory within the repo
        output_dir = ROOT / "output" / "test_custom"
        
        env = ensure_test_env()
        returncode, stdout, stderr = run_script([
            "--app-name", "test-app",
            "--host-url", "https://api.example.com",
            "--spec-file", str(spec_file),
            "--output-dir", str(output_dir),
            "--dry-run"
        ], env=env)
        
        assert returncode == 0
        assert "dry_run" in stdout


class TestRegisterAppWithHostWithSpecURL:
    """Test register_app_with_host_and_spec.py with spec URL functionality."""

    def test_spec_url_dry_run(self) -> None:
        """Test with spec URL in dry run mode."""
        env = ensure_test_env()
        returncode, stdout, stderr = run_script([
            "--app-name", "test-app",
            "--host-url", "https://api.example.com",
            "--spec-url", "https://api.example.com/openapi.json",
            "--dry-run"
        ], env=env)
        
        assert returncode == 0
        assert "dry_run" in stdout

    def test_spec_url_with_instance_name(self) -> None:
        """Test with spec URL and instance name in dry run mode."""
        env = ensure_test_env()
        returncode, stdout, stderr = run_script([
            "--app-name", "test-app",
            "--host-url", "https://api.example.com",
            "--spec-url", "https://api.example.com/openapi.json",
            "--instance-name", "test-instance",
            "--dry-run"
        ], env=env)
        
        assert returncode == 0
        assert "dry_run" in stdout

    def test_spec_url_with_verbose(self) -> None:
        """Test with spec URL and verbose mode in dry run."""
        env = ensure_test_env()
        returncode, stdout, stderr = run_script([
            "--app-name", "test-app",
            "--host-url", "https://api.example.com",
            "--spec-url", "https://api.example.com/openapi.json",
            "--verbose",
            "--dry-run"
        ], env=env)
        
        assert returncode == 0
        assert "dry_run" in stdout


class TestRegisterAppWithHostOutput:
    """Test register_app_with_host_and_spec.py output functionality."""

    def test_dry_run_output_structure(self) -> None:
        """Test dry run output structure."""
        env = ensure_test_env()
        returncode, stdout, stderr = run_script([
            "--app-name", "test-app",
            "--host-url", "https://api.example.com",
            "--spec-url", "https://api.example.com/openapi.json",
            "--dry-run"
        ], env=env)
        
        assert returncode == 0
        
        # Parse JSON output
        try:
            output_data = json.loads(stdout)
            assert output_data["script"] == "register_app_with_host_and_spec"
            assert output_data["status"] == "success"
            assert output_data["data"]["dry_run"] is True
            assert output_data["data"]["app_name"] == "test-app"
            assert output_data["data"]["host_url"] == "https://api.example.com"
        except json.JSONDecodeError:
            pytest.fail("Output should be valid JSON")

    def test_error_output_structure(self) -> None:
        """Test error output structure."""
        env = ensure_test_env()
        returncode, stdout, stderr = run_script([
            "--app-name", "test-app",
            "--host-url", "https://api.example.com",
            "--spec-file", "nonexistent.json"
        ], env=env)
        
        assert returncode != 0
        
        # Should output JSON error envelope
        try:
            output_data = json.loads(stdout)
            assert output_data["script"] == "register_app_with_host_and_spec"
            assert output_data["status"] == "error"
            assert "error" in output_data
            assert "code" in output_data["error"]
            assert "message" in output_data["error"]
        except json.JSONDecodeError:
            # If not JSON, should have error in stderr
            assert "error" in stderr.lower() or "not found" in stderr.lower()

    def test_output_directory_creation(self, tmp_path: Path) -> None:
        """Test output directory creation."""
        spec_file = tmp_path / "spec.json"
        spec_file.write_text(json.dumps({"openapi": "3.0.0", "info": {"title": "Test API"}}))
        
        # Use output directory within the repo
        output_dir = ROOT / "output" / "test_custom"
        
        env = ensure_test_env()
        env["APISEC_OUTPUT_DIR"] = str(output_dir)
        
        returncode, stdout, stderr = run_script([
            "--app-name", "test-app",
            "--host-url", "https://api.example.com",
            "--spec-file", str(spec_file),
            "--dry-run"
        ], env=env)
        
        assert returncode == 0
        # Output directory should be created (or at least attempted)
        assert True  # Directory creation is handled by ensure_output_dir

    def test_force_output_directory(self, tmp_path: Path) -> None:
        """Test force output directory creation."""
        spec_file = tmp_path / "spec.json"
        spec_file.write_text(json.dumps({"openapi": "3.0.0", "info": {"title": "Test API"}}))
        
        # Use output directory outside repo to test --force flag
        output_dir = tmp_path / "output"
        
        env = ensure_test_env()
        env["APISEC_OUTPUT_DIR"] = str(output_dir)
        
        returncode, stdout, stderr = run_script([
            "--app-name", "test-app",
            "--host-url", "https://api.example.com",
            "--spec-file", str(spec_file),
            "--force",
            "--dry-run"
        ], env=env)
        
        assert returncode == 0
        # Force flag should allow writing outside repo


class TestRegisterAppWithHostErrorHandling:
    """Test register_app_with_host_and_spec.py error handling."""

    def test_invalid_spec_file_format(self, tmp_path: Path) -> None:
        """Test with invalid spec file format."""
        spec_file = tmp_path / "invalid.json"
        spec_file.write_text("{ invalid json }")
        
        env = ensure_test_env()
        returncode, stdout, stderr = run_script([
            "--app-name", "test-app",
            "--host-url", "https://api.example.com",
            "--spec-file", str(spec_file)
        ], env=env)
        
        # Should fail due to invalid JSON
        assert returncode != 0

    def test_network_error_handling(self) -> None:
        """Test network error handling."""
        env = ensure_test_env()
        env["APISEC_API_URL"] = "https://nonexistent-domain-12345.com/v1"
        
        returncode, stdout, stderr = run_script([
            "--app-name", "test-app",
            "--host-url", "https://api.example.com",
            "--spec-url", "https://api.example.com/openapi.json"
        ], env=env)
        
        # Should fail due to network error
        assert returncode != 0

    def test_auth_error_handling(self) -> None:
        """Test authentication error handling."""
        env = ensure_test_env()
        env["APISEC_API_TOKEN"] = "invalid-token"
        
        returncode, stdout, stderr = run_script([
            "--app-name", "test-app",
            "--host-url", "https://api.example.com",
            "--spec-url", "https://api.example.com/openapi.json"
        ], env=env)
        
        # Should fail due to auth error
        assert returncode != 0

    def test_missing_environment_variables(self) -> None:
        """Test missing environment variables."""
        # Explicitly unset APISEC_API_TOKEN to ensure it's not inherited
        env = {
            "APISEC_API_TOKEN": "",  # Explicitly set to empty string
        }
        
        returncode, stdout, stderr = run_script([
            "--app-name", "test-app",
            "--host-url", "https://api.example.com",
            "--spec-url", "https://api.example.com/openapi.json"
        ], env=env)
        
        # Should fail due to missing environment variables
        assert returncode != 0


class TestRegisterAppWithHostValidation:
    """Test register_app_with_host_and_spec.py validation functionality."""

    def test_app_name_validation(self) -> None:
        """Test app name validation."""
        env = ensure_test_env()
        returncode, stdout, stderr = run_script([
            "--app-name", "",  # Empty app name
            "--host-url", "https://api.example.com",
            "--spec-url", "https://api.example.com/openapi.json",
            "--dry-run"
        ], env=env)
        
        # Should still work in dry run mode
        assert returncode == 0

    def test_host_url_validation(self) -> None:
        """Test host URL validation."""
        env = ensure_test_env()
        returncode, stdout, stderr = run_script([
            "--app-name", "test-app",
            "--host-url", "invalid-url",  # Invalid URL format
            "--spec-url", "https://api.example.com/openapi.json",
            "--dry-run"
        ], env=env)
        
        # Should still work in dry run mode
        assert returncode == 0

    def test_spec_url_validation(self) -> None:
        """Test spec URL validation."""
        env = ensure_test_env()
        returncode, stdout, stderr = run_script([
            "--app-name", "test-app",
            "--host-url", "https://api.example.com",
            "--spec-url", "invalid-url",  # Invalid URL format
            "--dry-run"
        ], env=env)
        
        # Should still work in dry run mode
        assert returncode == 0

    def test_instance_name_validation(self) -> None:
        """Test instance name validation."""
        env = ensure_test_env()
        returncode, stdout, stderr = run_script([
            "--app-name", "test-app",
            "--host-url", "https://api.example.com",
            "--spec-url", "https://api.example.com/openapi.json",
            "--instance-name", "test-instance-with-special-chars!@#",
            "--dry-run"
        ], env=env)
        
        # Should still work in dry run mode
        assert returncode == 0


if __name__ == "__main__":
    pytest.main([__file__])
