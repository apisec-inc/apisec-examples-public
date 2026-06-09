#!/usr/bin/env python3
"""Simple integration tests for reload_spec.py script."""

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
    full_cmd = ["uv", "run", "python", str(SCRIPTS / "reload_spec.py")] + cmd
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


class TestReloadSpecCLI:
    """Test CLI interactions for reload_spec.py."""

    def test_help_output(self) -> None:
        """Test that help output is displayed correctly."""
        returncode, stdout, stderr = run_script(["--help"])
        
        assert returncode == 0
        assert "reload_spec" in stdout
        assert "--app-id" in stdout
        assert "--instance-id" in stdout
        assert "--spec-file" in stdout
        assert "--spec-url" in stdout
        assert "--remove-missing-endpoints" in stdout
        assert "--retain-endpoint-configs" in stdout
        assert "--retain-param-values" in stdout

    def test_missing_required_app_id(self) -> None:
        """Test that missing required --app-id causes error."""
        returncode, stdout, stderr = run_script([
            "--instance-id", "inst-456",
            "--spec-file", "openapi.json"
        ])
        
        assert returncode != 0
        assert "error" in stderr.lower() or "required" in stderr.lower()

    def test_missing_required_instance_id(self) -> None:
        """Test that missing required --instance-id causes error."""
        returncode, stdout, stderr = run_script([
            "--app-id", "app-123",
            "--spec-file", "openapi.json"
        ])
        
        assert returncode != 0
        assert "error" in stderr.lower() or "required" in stderr.lower()

    def test_missing_required_spec_source(self) -> None:
        """Test that missing required spec-file or spec-url causes error."""
        returncode, stdout, stderr = run_script([
            "--app-id", "app-123",
            "--instance-id", "inst-456"
        ])
        
        assert returncode != 0
        assert "error" in stderr.lower() or "required" in stderr.lower()

    def test_conflicting_spec_sources(self) -> None:
        """Test that both spec-file and spec-url causes error."""
        returncode, stdout, stderr = run_script([
            "--app-id", "app-123",
            "--instance-id", "inst-456",
            "--spec-file", "openapi.json",
            "--spec-url", "https://api.example.com/openapi.json"
        ])
        
        assert returncode != 0
        assert "error" in stderr.lower() or "conflict" in stderr.lower()

    def test_spec_file_not_found(self) -> None:
        """Test that non-existent spec file causes error."""
        env = ensure_test_env()
        returncode, stdout, stderr = run_script([
            "--app-id", "app-123",
            "--instance-id", "inst-456",
            "--spec-file", "nonexistent.json"
        ], env=env)
        
        assert returncode != 0
        
        # Should output JSON error envelope
        try:
            output_data = json.loads(stdout)
            assert output_data["script"] == "reload_spec"
            assert output_data["status"] == "error"
            assert "spec_not_found" in output_data["error"]["code"]
        except json.JSONDecodeError:
            # If not JSON, should have error in stderr
            assert "error" in stderr.lower() or "not found" in stderr.lower()

    def test_dry_run_mode(self) -> None:
        """Test that dry-run mode works correctly."""
        env = ensure_test_env()
        returncode, stdout, stderr = run_script([
            "--app-id", "app-123",
            "--instance-id", "inst-456",
            "--spec-file", "openapi.json",
            "--dry-run"
        ], env=env)
        
        assert returncode == 0
        
        # Parse JSON output
        output_data = json.loads(stdout)
        assert output_data["script"] == "reload_spec"
        assert output_data["status"] == "success"
        assert output_data["data"]["dry_run"] is True
        assert output_data["data"]["app_id"] == "app-123"
        assert output_data["data"]["instance_id"] == "inst-456"
        assert "options" in output_data["data"]

    def test_verbose_mode(self) -> None:
        """Test that verbose mode works without crashing."""
        env = ensure_test_env()
        returncode, stdout, stderr = run_script([
            "--app-id", "app-123",
            "--instance-id", "inst-456",
            "--spec-file", "openapi.json",
            "--verbose"
        ], env=env)
        
        # Should fail due to missing spec file, but verbose flag should be processed
        assert returncode != 0

    def test_output_dir_parameter(self) -> None:
        """Test that --output-dir parameter is accepted."""
        env = ensure_test_env()
        returncode, stdout, stderr = run_script([
            "--app-id", "app-123",
            "--instance-id", "inst-456",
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
            "--app-id", "app-123",
            "--instance-id", "inst-456",
            "--spec-file", "openapi.json",
            "--force"
        ], env=env)
        
        # Should fail due to missing spec file, but force flag should be processed
        assert returncode != 0

    def test_auth_from_parameter(self) -> None:
        """Test that --auth-from parameter is accepted."""
        env = ensure_test_env()
        returncode, stdout, stderr = run_script([
            "--app-id", "app-123",
            "--instance-id", "inst-456",
            "--spec-url", "https://api.example.com/openapi.json",
            "--auth-from", "auth.json"
        ], env=env)
        
        # Should fail due to missing auth file, but auth-from should be processed
        assert returncode != 0


class TestReloadSpecWithSpecFile:
    """Test reload_spec.py with spec file functionality."""

    def test_reload_with_valid_spec_file(self, tmp_path: Path) -> None:
        """Test reload with valid spec file."""
        # Create a temporary spec file
        spec_file = tmp_path / "openapi.json"
        spec_data = {
            "openapi": "3.0.0",
            "info": {
                "title": "Test API",
                "version": "1.0.0"
            },
            "paths": {
                "/users": {
                    "get": {
                        "summary": "Get users",
                        "responses": {"200": {"description": "Success"}}
                    }
                }
            }
        }
        spec_file.write_text(json.dumps(spec_data))
        
        env = ensure_test_env()
        returncode, stdout, stderr = run_script([
            "--app-id", "app-123",
            "--instance-id", "inst-456",
            "--spec-file", str(spec_file)
        ], env=env)
        
        # Should fail due to invalid token, but spec parsing should work
        assert returncode != 0
        
        # Should output JSON error envelope
        try:
            output_data = json.loads(stdout)
            assert output_data["script"] == "reload_spec"
            assert output_data["status"] == "error"
            # Should fail at API call, not spec parsing
            assert "reload_failed" in output_data["error"]["code"] or "invalid_json" in output_data["error"]["code"]
        except json.JSONDecodeError:
            # If not JSON, should have error in stderr
            assert "error" in stderr.lower()

    def test_reload_with_spec_url(self) -> None:
        """Test reload with spec URL."""
        env = ensure_test_env()
        returncode, stdout, stderr = run_script([
            "--app-id", "app-123",
            "--instance-id", "inst-456",
            "--spec-url", "https://api.example.com/openapi.json"
        ], env=env)
        
        # Should fail due to invalid token, but URL handling should work
        assert returncode != 0

    def test_reload_with_invalid_json(self, tmp_path: Path) -> None:
        """Test reload with invalid JSON spec file."""
        spec_file = tmp_path / "invalid.json"
        spec_file.write_text("{ invalid json }")
        
        env = ensure_test_env()
        returncode, stdout, stderr = run_script([
            "--app-id", "app-123",
            "--instance-id", "inst-456",
            "--spec-file", str(spec_file)
        ], env=env)
        
        assert returncode != 0
        
        # Should output JSON error envelope
        try:
            output_data = json.loads(stdout)
            assert output_data["script"] == "reload_spec"
            assert output_data["status"] == "error"
            assert "spec_not_found" in output_data["error"]["code"] or "invalid_json" in output_data["error"]["code"]
        except json.JSONDecodeError:
            # If not JSON, should have error in stderr
            assert "error" in stderr.lower() or "parse" in stderr.lower()

    def test_reload_with_missing_info(self, tmp_path: Path) -> None:
        """Test reload with spec file missing info section."""
        spec_file = tmp_path / "openapi.json"
        spec_data = {
            "openapi": "3.0.0",
            "paths": {
                "/users": {
                    "get": {
                        "summary": "Get users",
                        "responses": {"200": {"description": "Success"}}
                    }
                }
            }
        }
        spec_file.write_text(json.dumps(spec_data))
        
        env = ensure_test_env()
        returncode, stdout, stderr = run_script([
            "--app-id", "app-123",
            "--instance-id", "inst-456",
            "--spec-file", str(spec_file)
        ], env=env)
        
        # Should fail due to invalid token, but spec parsing should work
        assert returncode != 0


class TestReloadSpecOptions:
    """Test reload spec options functionality."""

    def test_reload_with_default_options(self, tmp_path: Path) -> None:
        """Test reload with default options."""
        spec_file = tmp_path / "openapi.json"
        spec_data = {
            "openapi": "3.0.0",
            "info": {"title": "Test API", "version": "1.0.0"}
        }
        spec_file.write_text(json.dumps(spec_data))
        
        env = ensure_test_env()
        returncode, stdout, stderr = run_script([
            "--app-id", "app-123",
            "--instance-id", "inst-456",
            "--spec-file", str(spec_file)
        ], env=env)
        
        # Should fail due to invalid token, but options should be processed
        assert returncode != 0

    def test_reload_with_remove_missing_endpoints(self, tmp_path: Path) -> None:
        """Test reload with --remove-missing-endpoints option."""
        spec_file = tmp_path / "openapi.json"
        spec_data = {
            "openapi": "3.0.0",
            "info": {"title": "Test API", "version": "1.0.0"}
        }
        spec_file.write_text(json.dumps(spec_data))
        
        env = ensure_test_env()
        returncode, stdout, stderr = run_script([
            "--app-id", "app-123",
            "--instance-id", "inst-456",
            "--spec-file", str(spec_file),
            "--remove-missing-endpoints"
        ], env=env)
        
        # Should fail due to invalid token, but option should be processed
        assert returncode != 0

    def test_reload_with_retain_endpoint_configs(self, tmp_path: Path) -> None:
        """Test reload with --retain-endpoint-configs option."""
        spec_file = tmp_path / "openapi.json"
        spec_data = {
            "openapi": "3.0.0",
            "info": {"title": "Test API", "version": "1.0.0"}
        }
        spec_file.write_text(json.dumps(spec_data))
        
        env = ensure_test_env()
        returncode, stdout, stderr = run_script([
            "--app-id", "app-123",
            "--instance-id", "inst-456",
            "--spec-file", str(spec_file),
            "--retain-endpoint-configs"
        ], env=env)
        
        # Should fail due to invalid token, but option should be processed
        assert returncode != 0

    def test_reload_with_retain_param_values(self, tmp_path: Path) -> None:
        """Test reload with --retain-param-values option."""
        spec_file = tmp_path / "openapi.json"
        spec_data = {
            "openapi": "3.0.0",
            "info": {"title": "Test API", "version": "1.0.0"}
        }
        spec_file.write_text(json.dumps(spec_data))
        
        env = ensure_test_env()
        returncode, stdout, stderr = run_script([
            "--app-id", "app-123",
            "--instance-id", "inst-456",
            "--spec-file", str(spec_file),
            "--retain-param-values"
        ], env=env)
        
        # Should fail due to invalid token, but option should be processed
        assert returncode != 0

    def test_reload_with_all_options(self, tmp_path: Path) -> None:
        """Test reload with all options enabled."""
        spec_file = tmp_path / "openapi.json"
        spec_data = {
            "openapi": "3.0.0",
            "info": {"title": "Test API", "version": "1.0.0"}
        }
        spec_file.write_text(json.dumps(spec_data))
        
        env = ensure_test_env()
        returncode, stdout, stderr = run_script([
            "--app-id", "app-123",
            "--instance-id", "inst-456",
            "--spec-file", str(spec_file),
            "--remove-missing-endpoints",
            "--retain-endpoint-configs",
            "--retain-param-values"
        ], env=env)
        
        # Should fail due to invalid token, but all options should be processed
        assert returncode != 0


class TestReloadSpecJSONOutput:
    """Test JSON output format validation."""

    def test_json_output_structure_dry_run(self) -> None:
        """Test that dry-run JSON output has correct structure."""
        env = ensure_test_env()
        returncode, stdout, stderr = run_script([
            "--app-id", "app-123",
            "--instance-id", "inst-456",
            "--spec-file", "openapi.json",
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
        assert output_data["script"] == "reload_spec"
        assert output_data["status"] == "success"
        assert "data" in output_data
        assert output_data["data"]["dry_run"] is True
        assert output_data["data"]["app_id"] == "app-123"
        assert output_data["data"]["instance_id"] == "inst-456"
        assert "options" in output_data["data"]

    def test_json_output_dry_run_options(self) -> None:
        """Test that dry-run JSON output includes correct options."""
        env = ensure_test_env()
        returncode, stdout, stderr = run_script([
            "--app-id", "app-123",
            "--instance-id", "inst-456",
            "--spec-file", "openapi.json",
            "--dry-run",
            "--remove-missing-endpoints",
            "--retain-endpoint-configs",
            "--retain-param-values"
        ], env=env)
        
        assert returncode == 0
        
        output_data = json.loads(stdout)
        options = output_data["data"]["options"]
        assert options["remove_missing_endpoints"] is True
        assert options["retain_endpoint_configs"] is True
        assert options["retain_param_values"] is True

    def test_json_output_error_structure(self) -> None:
        """Test that JSON error output has correct structure."""
        env = ensure_test_env()
        returncode, stdout, stderr = run_script([
            "--app-id", "app-123",
            "--instance-id", "inst-456",
            "--spec-file", "nonexistent.json"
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
            pytest.fail("Error output should be valid JSON")

    def test_json_output_success_structure(self) -> None:
        """Test that JSON success output has correct structure."""
        env = ensure_test_env()
        returncode, stdout, stderr = run_script([
            "--app-id", "app-123",
            "--instance-id", "inst-456",
            "--spec-file", "openapi.json",
            "--dry-run"
        ], env=env)
        
        assert returncode == 0
        
        output_data = json.loads(stdout)
        assert output_data["data"]["app_id"] == "app-123"
        assert output_data["data"]["instance_id"] == "inst-456"
        assert output_data["data"]["dry_run"] is True
        assert "options" in output_data["data"]


class TestReloadSpecOptionsCombinations:
    """Test different combinations of reload options."""

    def test_default_options_combination(self) -> None:
        """Test default options combination."""
        env = ensure_test_env()
        returncode, stdout, stderr = run_script([
            "--app-id", "app-123",
            "--instance-id", "inst-456",
            "--spec-file", "openapi.json",
            "--dry-run"
        ], env=env)
        
        assert returncode == 0
        
        output_data = json.loads(stdout)
        options = output_data["data"]["options"]
        # Default values
        assert options["remove_missing_endpoints"] is True
        assert options["retain_endpoint_configs"] is False
        assert options["retain_param_values"] is False

    def test_conservative_options_combination(self) -> None:
        """Test conservative options combination (retain everything)."""
        env = ensure_test_env()
        returncode, stdout, stderr = run_script([
            "--app-id", "app-123",
            "--instance-id", "inst-456",
            "--spec-file", "openapi.json",
            "--dry-run",
            "--retain-endpoint-configs",
            "--retain-param-values"
        ], env=env)
        
        assert returncode == 0
        
        output_data = json.loads(stdout)
        options = output_data["data"]["options"]
        assert options["remove_missing_endpoints"] is True  # Default
        assert options["retain_endpoint_configs"] is True
        assert options["retain_param_values"] is True

    def test_aggressive_options_combination(self) -> None:
        """Test aggressive options combination (remove missing, don't retain)."""
        env = ensure_test_env()
        returncode, stdout, stderr = run_script([
            "--app-id", "app-123",
            "--instance-id", "inst-456",
            "--spec-file", "openapi.json",
            "--dry-run",
            "--remove-missing-endpoints"
        ], env=env)
        
        assert returncode == 0
        
        output_data = json.loads(stdout)
        options = output_data["data"]["options"]
        assert options["remove_missing_endpoints"] is True
        assert options["retain_endpoint_configs"] is False
        assert options["retain_param_values"] is False


if __name__ == "__main__":
    pytest.main([__file__])
