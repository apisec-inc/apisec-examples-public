"""E2E tests for batch_fetch_update_reload.py against a live APIsec tenant.

Why: Validates complete workflow with mocked fetch but real APIsec API calls.
Tests 3 scenarios: create new, reload same options, reload different options.
"""

from __future__ import annotations

import json
import sys
from collections.abc import Generator
from pathlib import Path
from typing import Any
from unittest.mock import patch

import pytest

# Add scripts to path
SCRIPTS_DIR = Path(__file__).resolve().parents[2] / "scripts" / "examples"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from batch_fetch_update_reload import main

# Test configuration
LOCAL_SPEC = "config/private/example_openapi_spec.json"
TEST_MAPPING = "config/test_mapping_e2e.json"
ENV_PREFIX = "TEST E2E"  # Can be any custom prefix now


def mock_fetch_spec(
    spec_url: str, auth_config: str, output_dir: str, oauth_token_url: str | None, correlation_id: str
) -> str:
    """Mock fetch_spec to return local file path instead of downloading.
    
    Why: Bypasses actual download while testing rest of workflow.
    """
    # Return the local spec file path
    return LOCAL_SPEC


@pytest.fixture
def test_mapping_file() -> Generator[Path, None, None]:
    """Use pre-configured test mapping file (manually edited with real app IDs).
    
    Why: User has already configured the mapping file with:
    - App 1: Empty app_id (tests create)
    - App 2: Real app_id/instance_id (tests reload)
    - App 3: Real app_id/instance_id (tests reload with different options)
    """
    mapping_file = Path(TEST_MAPPING)
    
    if not mapping_file.exists():
        pytest.fail(f"Test mapping file not found: {TEST_MAPPING}. Please create it first.")
    
    # Backup original before test
    backup_file = Path(f"{TEST_MAPPING}.backup")
    with mapping_file.open("r") as f:
        original_content = f.read()
    with backup_file.open("w") as f:
        f.write(original_content)
    
    yield mapping_file
    
    # Restore original after test
    with backup_file.open("r") as f:
        backup_content = f.read()
    with mapping_file.open("w") as f:
        f.write(backup_content)
    backup_file.unlink()


@patch("batch_fetch_update_reload.fetch_spec", side_effect=mock_fetch_spec)
def test_batch_create_new_apps(mock_fetch: Any, test_mapping_file: Path, capsys: Any, monkeypatch: Any) -> None:
    """Test creating new apps (first run with empty app_ids).
    
    Why: Validates script can create apps and populate mapping file.
    
    Note: Requires APISEC_API_TOKEN to be set in environment.
    """
    import os
    
    # Check if APISEC_API_TOKEN is set
    if not os.getenv("APISEC_API_TOKEN"):
        pytest.skip("APISEC_API_TOKEN not set - cannot run E2E test")
    
    # Enable verbose logging for debugging
    monkeypatch.setenv("LOG_LEVEL", "DEBUG")
    # Set the UI host for URL construction
    monkeypatch.setenv("APISEC_HOST", "https://your-tenant.apisecapps.com")
    
    # Simulate command line args
    test_args = [
        "batch_fetch_update_reload.py",
        "--mapping",
        str(test_mapping_file),
        "--env-prefix",
        ENV_PREFIX,
        "--update-mapping",
        "--verbose",  # Enable verbose mode
    ]

    # Capture output - need to do this in the SystemExit handler
    exit_code = None
    captured_out = ""
    captured_err = ""
    
    with patch("sys.argv", test_args):
        try:
            main()
        except SystemExit as e:
            exit_code = e.code
            # Capture output immediately when SystemExit is raised
            captured = capsys.readouterr()
            captured_out = captured.out
            captured_err = captured.err
    
    # Print logs for debugging
    print("\n=== DEBUG LOGS (stderr) ===")
    print(captured_err)
    print("\n=== JSON OUTPUT (stdout) ===")
    print(captured_out)
    
    # Verify exit code
    assert exit_code == 0, f"Script should exit with 0 for success, got {exit_code}"
    
    # Parse JSON output
    if not captured_out:
        pytest.fail("No output from script - check debug logs above")
    
    output = json.loads(captured_out)

    # Verify success
    assert output["status"] in ["success", "partial_success"]
    assert output["data"]["total_apis"] == 3  # You have 3 apps in mapping file
    assert output["data"]["mapping_updated"] is True

    # Verify mapping file was updated with app IDs
    with test_mapping_file.open() as f:
        updated_mapping = json.load(f)

    # Print results for each app
    for idx, app in enumerate(updated_mapping["apps"]):
        result = output["data"]["results"][idx]
        print(f"\nApp {idx + 1}: {app['app_name']}")
        print(f"  Operation: {result['operation']}")
        print(f"  Status: {result['status']}")
        print(f"  App ID: {result['app_id']}")
        print(f"  Instance ID: {result['instance_id']}")
        print(f"  App URL: {result['app_url']}")
        print(f"  Host URL: {result['host_url']}")
        
        # Verify all apps now have IDs
        assert app["app_id"] != "", f"App {app['app_name']} should have app_id"
        assert app["instance_id"] != "", f"App {app['app_name']} should have instance_id"
        
        # Verify URL is constructed correctly
        if result["app_id"] and result["instance_id"]:
            expected_url = f"https://your-tenant.apisecapps.com/application/{result['app_id']}/instance/{result['instance_id']}"
            assert result["app_url"] == expected_url, f"App URL mismatch: expected {expected_url}, got {result['app_url']}"


@patch("batch_fetch_update_reload.fetch_spec", side_effect=mock_fetch_spec)
def test_batch_reload_existing_apps(mock_fetch: Any, capsys: Any) -> None:
    """Test reloading existing apps (second run with populated app_ids).
    
    Why: Validates script can reload specs for existing apps.
    
    Note: Run this after test_batch_create_new_apps has populated IDs.
    """
    # Load the mapping file that should have been populated by create test
    mapping_file = Path(TEST_MAPPING)
    if not mapping_file.exists():
        pytest.skip("Mapping file not found - run create test first")

    with mapping_file.open() as f:
        mapping_data = json.load(f)

    # Verify we have app IDs
    if not all(app.get("app_id") for app in mapping_data["apps"]):
        pytest.skip("No app_ids in mapping file - run create test first")

    # Simulate command line args (without --update-mapping since IDs exist)
    test_args = ["batch_fetch_update_reload.py", "--mapping", str(mapping_file), "--env-prefix", ENV_PREFIX]

    with patch("sys.argv", test_args):
        try:
            main()
        except SystemExit as e:
            assert e.code == 0, "Script should exit with 0 for success"

    # Capture output
    captured = capsys.readouterr()
    output = json.loads(captured.out)

    # Verify success
    assert output["status"] in ["success", "partial_success"]
    assert output["data"]["total_apis"] == 2

    # All operations should be "reload" not "create"
    for result in output["data"]["results"]:
        assert result["operation"] == "reload", f"Expected reload, got {result['operation']}"
        print(f"✓ Reloaded: {result['app_name']} - {result['app_id']}")
        print(f"  URL: {result['app_url']}")
        
        # Verify URL is constructed correctly
        if result["app_id"] and result["instance_id"]:
            expected_url = f"https://your-tenant.apisecapps.com/application/{result['app_id']}/instance/{result['instance_id']}"
            assert result["app_url"] == expected_url, f"App URL mismatch: expected {expected_url}, got {result['app_url']}"


if __name__ == "__main__":
    pytest.main([__file__, "-v", "-s"])

