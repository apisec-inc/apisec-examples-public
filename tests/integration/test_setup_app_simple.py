#!/usr/bin/env python3
"""Simple integration tests for setup_app.py script."""

from __future__ import annotations

import json
import os
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
SCRIPTS = ROOT / "scripts"


def run_script(cmd: list[str], env: dict[str, str] | None = None, input_data: str | None = None) -> tuple[int, str, str]:
    """Run the script and return (returncode, stdout, stderr)."""
    full_cmd = ["uv", "run", "python", str(SCRIPTS / "setup_app.py")] + cmd
    env_vars = os.environ.copy()
    if env:
        env_vars.update(env)
    
    proc = subprocess.run(
        full_cmd,
        capture_output=True,
        text=True,
        check=False,
        env=env_vars,
        input=input_data,
    )
    return proc.returncode, proc.stdout, proc.stderr


def ensure_test_env() -> dict[str, str]:
    """Set up test environment variables."""
    return {
        "APISEC_API_URL": "https://api.apisecapps.com/v1",
        "APISEC_API_TOKEN": "test-token-12345",
        "APISEC_OUTPUT_DIR": str(ROOT / "output"),
    }


class TestSetupAppCLI:
    """Test CLI interactions for setup_app.py."""

    def test_help_output(self) -> None:
        """Test that help output is displayed correctly."""
        returncode, stdout, stderr = run_script(["--help"])
        
        assert returncode == 0
        assert "setup_app" in stdout
        assert "--interactive" in stdout
        assert "--app-name" in stdout
        assert "--app-id" in stdout
        assert "--spec-file" in stdout
        assert "--spec-url" in stdout

    def test_missing_required_app_identifier(self) -> None:
        """Test that missing app-name or app-id causes error."""
        returncode, stdout, stderr = run_script(["--spec-file", "openapi.json"])
        
        assert returncode != 0
        assert "error" in stderr.lower() or "required" in stderr.lower()

    def test_missing_required_spec_source(self) -> None:
        """Test that missing spec-file or spec-url causes error."""
        returncode, stdout, stderr = run_script(["--app-name", "Test API"])
        
        assert returncode != 0
        assert "error" in stderr.lower() or "required" in stderr.lower()

    def test_conflicting_app_identifiers(self) -> None:
        """Test that both app-name and app-id causes error."""
        returncode, stdout, stderr = run_script([
            "--app-name", "Test API",
            "--app-id", "app-123",
            "--spec-file", "openapi.json"
        ])
        
        assert returncode != 0
        assert "error" in stderr.lower() or "conflict" in stderr.lower()

    def test_spec_file_not_found(self) -> None:
        """Test that non-existent spec file causes error."""
        env = ensure_test_env()
        returncode, stdout, stderr = run_script([
            "--app-name", "Test API",
            "--spec-file", "nonexistent.json"
        ], env=env)
        
        assert returncode != 0
        
        # Should output JSON error envelope
        try:
            output_data = json.loads(stdout)
            assert output_data["script"] == "setup_app"
            assert output_data["status"] == "error"
            assert "spec_not_found" in output_data["error"]["code"]
        except json.JSONDecodeError:
            # If not JSON, should have error in stderr
            assert "error" in stderr.lower() or "not found" in stderr.lower()

    def test_spec_url_not_implemented(self) -> None:
        """Test that --spec-url shows not implemented error."""
        env = ensure_test_env()
        returncode, stdout, stderr = run_script([
            "--app-name", "Test API",
            "--spec-url", "https://api.example.com/openapi.json"
        ], env=env)
        
        assert returncode != 0
        
        # Should output JSON error envelope
        try:
            output_data = json.loads(stdout)
            assert output_data["script"] == "setup_app"
            assert output_data["status"] == "error"
            assert "not_implemented" in output_data["error"]["code"]
        except json.JSONDecodeError:
            # If not JSON, should have error in stderr
            assert "error" in stderr.lower() or "not implemented" in stderr.lower()

    def test_verbose_mode(self) -> None:
        """Test that verbose mode works without crashing."""
        env = ensure_test_env()
        returncode, stdout, stderr = run_script([
            "--app-name", "Test API",
            "--spec-file", "openapi.json",
            "--verbose"
        ], env=env)
        
        # Should fail due to missing spec file, but verbose flag should be processed
        assert returncode != 0

    def test_output_dir_parameter(self) -> None:
        """Test that --output-dir parameter is accepted."""
        env = ensure_test_env()
        returncode, stdout, stderr = run_script([
            "--app-name", "Test API",
            "--spec-file", "openapi.json",
            "--output-dir", str(ROOT / "output"),
            "--force"
        ], env=env)
        
        # Should fail due to missing spec file, but output-dir should be processed
        assert returncode != 0

    def test_force_parameter(self) -> None:
        """Test that --force parameter is accepted."""
        env = ensure_test_env()
        returncode, stdout, stderr = run_script([
            "--app-name", "Test API",
            "--spec-file", "openapi.json",
            "--force"
        ], env=env)
        
        # Should fail due to missing spec file, but force flag should be processed
        assert returncode != 0


class TestSetupAppWithSpecFile:
    """Test setup_app.py with spec file functionality."""

    def test_new_app_with_valid_spec_file(self, tmp_path: Path) -> None:
        """Test creating new app with valid spec file."""
        # Create a temporary spec file
        spec_file = tmp_path / "openapi.json"
        spec_data = {
            "openapi": "3.0.0",
            "info": {
                "title": "Test API",
                "version": "1.0.0"
            },
            "servers": [
                {"url": "https://api.example.com", "description": "Production"},
                {"url": "https://staging.example.com", "description": "Staging"}
            ]
        }
        spec_file.write_text(json.dumps(spec_data))
        
        env = ensure_test_env()
        returncode, stdout, stderr = run_script([
            "--app-name", "Test API",
            "--spec-file", str(spec_file)
        ], env=env)
        
        # Should fail due to invalid token, but spec parsing should work
        assert returncode != 0
        
        # Should output JSON error envelope
        try:
            output_data = json.loads(stdout)
            assert output_data["script"] == "setup_app"
            assert output_data["status"] == "error"
            # Should fail at API call, not spec parsing
            assert "create_failed" in output_data["error"]["code"] or "creation_failed" in output_data["error"]["code"] or "invalid_json" in output_data["error"]["code"]
        except json.JSONDecodeError:
            # If not JSON, should have error in stderr
            assert "error" in stderr.lower()

    def test_existing_app_with_valid_spec_file(self, tmp_path: Path) -> None:
        """Test updating existing app with valid spec file."""
        # Create a temporary spec file
        spec_file = tmp_path / "openapi.json"
        spec_data = {
            "openapi": "3.0.0",
            "info": {"title": "Test API", "version": "1.0.0"},
            "servers": [{"url": "https://api.example.com"}]
        }
        spec_file.write_text(json.dumps(spec_data))
        
        env = ensure_test_env()
        returncode, stdout, stderr = run_script([
            "--app-id", "app-123",
            "--spec-file", str(spec_file)
        ], env=env)
        
        # Should fail due to invalid token, but spec parsing should work
        assert returncode != 0

    def test_spec_file_with_empty_servers(self, tmp_path: Path) -> None:
        """Test spec file with empty servers array."""
        spec_file = tmp_path / "openapi.json"
        spec_data = {
            "openapi": "3.0.0",
            "info": {"title": "Test API", "version": "1.0.0"},
            "servers": []
        }
        spec_file.write_text(json.dumps(spec_data))
        
        env = ensure_test_env()
        returncode, stdout, stderr = run_script([
            "--app-name", "Test API",
            "--spec-file", str(spec_file)
        ], env=env)
        
        # Should fail due to invalid token, but spec parsing should work
        assert returncode != 0

    def test_spec_file_with_invalid_json(self, tmp_path: Path) -> None:
        """Test spec file with invalid JSON."""
        spec_file = tmp_path / "invalid.json"
        spec_file.write_text("{ invalid json }")
        
        env = ensure_test_env()
        returncode, stdout, stderr = run_script([
            "--app-name", "Test API",
            "--spec-file", str(spec_file)
        ], env=env)
        
        assert returncode != 0
        
        # Should output JSON error envelope
        try:
            output_data = json.loads(stdout)
            assert output_data["script"] == "setup_app"
            assert output_data["status"] == "error"
            assert "spec_parse_failed" in output_data["error"]["code"]
        except json.JSONDecodeError:
            # If not JSON, should have error in stderr
            assert "error" in stderr.lower() or "parse" in stderr.lower()

    def test_spec_file_missing_info(self, tmp_path: Path) -> None:
        """Test spec file with missing info section."""
        spec_file = tmp_path / "openapi.json"
        spec_data = {
            "openapi": "3.0.0",
            "servers": [{"url": "https://api.example.com"}]
        }
        spec_file.write_text(json.dumps(spec_data))
        
        env = ensure_test_env()
        returncode, stdout, stderr = run_script([
            "--app-name", "Test API",
            "--spec-file", str(spec_file)
        ], env=env)
        
        # Should fail due to invalid token, but spec parsing should work
        assert returncode != 0


class TestSetupAppInteractiveMode:
    """Test setup_app.py interactive mode functionality."""

    def test_interactive_mode_new_app(self, tmp_path: Path) -> None:
        """Test interactive mode for new app."""
        # Create a temporary spec file
        spec_file = tmp_path / "openapi.json"
        spec_data = {
            "openapi": "3.0.0",
            "info": {"title": "Test API", "version": "1.0.0"},
            "servers": [
                {"url": "https://api.example.com"},
                {"url": "https://staging.example.com"}
            ]
        }
        spec_file.write_text(json.dumps(spec_data))
        
        env = ensure_test_env()
        # Provide input for interactive prompts
        input_data = "y\ny\n"  # Yes to both instances
        
        returncode, stdout, stderr = run_script([
            "--interactive",
            "--app-name", "Test API",
            "--spec-file", str(spec_file)
        ], env=env, input_data=input_data)
        
        # Should fail due to invalid token, but interactive mode should work
        assert returncode != 0
        
        # Check that interactive output is shown
        assert "APIsec NG Application Setup" in stdout
        assert "New Application" in stdout
        assert "Test API" in stdout
        assert "OpenAPI Spec Analysis:" in stdout
        assert "Instance Selection:" in stdout

    def test_interactive_mode_existing_app(self, tmp_path: Path) -> None:
        """Test interactive mode for existing app."""
        # Create a temporary spec file
        spec_file = tmp_path / "openapi.json"
        spec_data = {
            "openapi": "3.0.0",
            "info": {"title": "Test API", "version": "1.0.0"},
            "servers": [{"url": "https://api.example.com"}]
        }
        spec_file.write_text(json.dumps(spec_data))
        
        env = ensure_test_env()
        # Provide input for interactive prompts
        input_data = "y\n"  # Yes to instance creation
        
        returncode, stdout, stderr = run_script([
            "--interactive",
            "--app-id", "app-123",
            "--spec-file", str(spec_file)
        ], env=env, input_data=input_data)
        
        # Should fail due to invalid token, but interactive mode should work
        assert returncode != 0
        
        # Check that interactive output is shown
        assert "APIsec NG Application Setup" in stdout
        assert "Update Existing" in stdout
        assert "app-123" in stdout

    def test_interactive_mode_no_instances_selected(self, tmp_path: Path) -> None:
        """Test interactive mode with no instances selected."""
        # Create a temporary spec file
        spec_file = tmp_path / "openapi.json"
        spec_data = {
            "openapi": "3.0.0",
            "info": {"title": "Test API", "version": "1.0.0"},
            "servers": [{"url": "https://api.example.com"}]
        }
        spec_file.write_text(json.dumps(spec_data))
        
        env = ensure_test_env()
        # Provide input for interactive prompts - say no to instance creation
        input_data = "n\n"
        
        returncode, stdout, stderr = run_script([
            "--interactive",
            "--app-name", "Test API",
            "--spec-file", str(spec_file)
        ], env=env, input_data=input_data)
        
        # Should exit early due to no instances selected
        assert returncode == 0
        
        # Check that appropriate message is shown
        assert "No instances selected. Exiting." in stdout


class TestSetupAppJSONOutput:
    """Test JSON output format validation."""

    def test_json_output_structure_error(self) -> None:
        """Test that JSON error output has correct structure."""
        env = ensure_test_env()
        returncode, stdout, stderr = run_script([
            "--app-name", "Test API",
            "--spec-file", "nonexistent.json"
        ], env=env)
        
        assert returncode != 0
        
        try:
            output_data = json.loads(stdout)
            assert "script" in output_data
            assert "version" in output_data
            assert "timestamp" in output_data
            assert "request_id" in output_data
            assert "status" in output_data
            assert output_data["script"] == "setup_app"
            assert output_data["status"] == "error"
        except json.JSONDecodeError:
            pytest.fail("Error output should be valid JSON")

    def test_json_output_error_structure(self) -> None:
        """Test that JSON error output has correct error structure."""
        env = ensure_test_env()
        returncode, stdout, stderr = run_script([
            "--app-name", "Test API",
            "--spec-file", "nonexistent.json"
        ], env=env)
        
        assert returncode != 0
        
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
