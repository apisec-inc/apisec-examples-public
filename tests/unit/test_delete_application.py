"""Unit tests for delete_application script.

Why: Ensures delete operations work correctly with proper validation,
error handling, and safety guardrails before hitting production.
"""

from __future__ import annotations

import json
from pathlib import Path
from unittest.mock import patch

import pytest


@pytest.fixture
def mock_env_config():
    """Mock environment configuration for testing.
    
    Why: Provides consistent test configuration without requiring
    environment variables to be set.
    """
    from common import EnvConfig
    
    return EnvConfig(
        apisec_host="https://test.apisecapps.com",
        apisec_api_url="https://test.apisecapps.com/v1",
        apisec_api_token="Bearer test-token-1234",
        apisec_output_dir="output"
    )


@pytest.fixture
def sample_app_data():
    """Sample application data for testing.
    
    Why: Provides realistic test data matching API response format.
    """
    return {
        "id": "01999abc-1234-5678-9abc-def012345678",
        "name": "Test Application",
        "status": "active",
        "createdAt": "2025-10-03T12:00:00Z"
    }


def test_parse_args_requires_app_id():
    """Test that --app-id is required.
    
    Why: Ensures users must explicitly specify which application to delete,
    preventing accidental deletions.
    """
    import sys
    from io import StringIO
    
    # Import the script module
    sys.path.insert(0, str(Path(__file__).parents[2] / "scripts"))
    from delete_application import parse_args
    
    # Test missing app-id
    with patch('sys.argv', ['delete_application.py']):
        with patch('sys.stderr', new=StringIO()):
            with pytest.raises(SystemExit) as exc_info:
                parse_args()
            assert exc_info.value.code == 2


def test_parse_args_with_app_id():
    """Test that app-id argument is parsed correctly.
    
    Why: Validates proper argument parsing for the required app-id parameter.
    """
    import sys
    sys.path.insert(0, str(Path(__file__).parents[2] / "scripts"))
    from delete_application import parse_args
    
    test_app_id = "01999abc-1234-5678-9abc-def012345678"
    
    with patch('sys.argv', ['delete_application.py', '--app-id', test_app_id]):
        args = parse_args()
        assert args.app_id == test_app_id
        assert args.yes is False  # Default
        assert args.dry_run is False  # Default


def test_parse_args_with_yes_flag():
    """Test that --yes flag skips confirmation.
    
    Why: Ensures automation flag works correctly for CI/CD pipelines.
    """
    import sys
    sys.path.insert(0, str(Path(__file__).parents[2] / "scripts"))
    from delete_application import parse_args
    
    test_app_id = "01999abc-1234-5678-9abc-def012345678"
    
    with patch('sys.argv', ['delete_application.py', '--app-id', test_app_id, '--yes']):
        args = parse_args()
        assert args.yes is True


def test_parse_args_with_dry_run():
    """Test that --dry-run flag is parsed.
    
    Why: Validates safe testing mode is available.
    """
    import sys
    sys.path.insert(0, str(Path(__file__).parents[2] / "scripts"))
    from delete_application import parse_args
    
    test_app_id = "01999abc-1234-5678-9abc-def012345678"
    
    with patch('sys.argv', ['delete_application.py', '--app-id', test_app_id, '--dry-run']):
        args = parse_args()
        assert args.dry_run is True


def test_verify_application_exists_success(mock_env_config, sample_app_data):
    """Test successful application verification.
    
    Why: Ensures we can properly verify an application exists before deletion.
    """
    import sys
    sys.path.insert(0, str(Path(__file__).parents[2] / "scripts"))
    from delete_application import verify_application_exists
    
    correlation_id = "test-correlation-id"
    
    with patch('delete_application.run_curl') as mock_curl:
        mock_curl.return_value = (0, json.dumps(sample_app_data), "")
        
        result = verify_application_exists(
            mock_env_config,
            sample_app_data["id"],
            correlation_id
        )
        
        assert result["id"] == sample_app_data["id"]
        assert result["name"] == sample_app_data["name"]


def test_verify_application_not_found(mock_env_config):
    """Test handling of non-existent application.
    
    Why: Ensures clear error message when application doesn't exist.
    """
    import sys
    sys.path.insert(0, str(Path(__file__).parents[2] / "scripts"))
    from delete_application import verify_application_exists
    
    correlation_id = "test-correlation-id"
    app_id = "01999nonexistent"
    
    error_response = {
        "status": "error",
        "error": {
            "message": "Application not found"
        }
    }
    
    with patch('delete_application.run_curl') as mock_curl:
        mock_curl.return_value = (0, json.dumps(error_response), "")
        
        with pytest.raises(SystemExit) as exc_info:
            verify_application_exists(mock_env_config, app_id, correlation_id)
        
        assert exc_info.value.code == 4


def test_verify_application_network_error(mock_env_config):
    """Test handling of network errors during verification.
    
    Why: Ensures proper error handling for network failures.
    """
    import sys
    sys.path.insert(0, str(Path(__file__).parents[2] / "scripts"))
    from delete_application import verify_application_exists
    
    correlation_id = "test-correlation-id"
    app_id = "01999abc-1234-5678-9abc-def012345678"
    
    with patch('delete_application.run_curl') as mock_curl:
        mock_curl.return_value = (1, "", "Network error")
        
        with pytest.raises(SystemExit) as exc_info:
            verify_application_exists(mock_env_config, app_id, correlation_id)
        
        assert exc_info.value.code == 3


def test_delete_application_success(mock_env_config):
    """Test successful application deletion.
    
    Why: Validates deletion API call works correctly.
    """
    import sys
    sys.path.insert(0, str(Path(__file__).parents[2] / "scripts"))
    from delete_application import delete_application
    
    app_id = "01999abc-1234-5678-9abc-def012345678"
    correlation_id = "test-correlation-id"
    
    with patch('delete_application.curl_json_or_exit') as mock_curl:
        mock_curl.return_value = {
            "timestamp": "2025-10-03T12:00:00Z"
        }
        
        result = delete_application(
            mock_env_config,
            app_id,
            correlation_id,
            verbose=False
        )
        
        assert result["app_id"] == app_id
        assert result["deleted"] is True
        assert "timestamp" in result


def test_prompt_confirmation_accepts():
    """Test confirmation prompt accepts correct input.
    
    Why: Ensures confirmation prompt works for user safety.
    """
    import sys
    sys.path.insert(0, str(Path(__file__).parents[2] / "scripts"))
    from delete_application import prompt_confirmation
    
    app_id = "01999abc-1234-5678-9abc-def012345678"
    app_data = {"name": "Test App"}
    
    with patch('builtins.input', return_value=f"DELETE {app_id}"):
        result = prompt_confirmation(app_id, app_data)
        assert result is True


def test_prompt_confirmation_rejects():
    """Test confirmation prompt rejects incorrect input.
    
    Why: Ensures typos or wrong input prevent accidental deletion.
    """
    import sys
    sys.path.insert(0, str(Path(__file__).parents[2] / "scripts"))
    from delete_application import prompt_confirmation
    
    app_id = "01999abc-1234-5678-9abc-def012345678"
    app_data = {"name": "Test App"}
    
    with patch('builtins.input', return_value="DELETE wrong-id"):
        result = prompt_confirmation(app_id, app_data)
        assert result is False


def test_prompt_confirmation_keyboard_interrupt():
    """Test confirmation prompt handles Ctrl+C gracefully.
    
    Why: Ensures user can cancel operation with keyboard interrupt.
    """
    import sys
    sys.path.insert(0, str(Path(__file__).parents[2] / "scripts"))
    from delete_application import prompt_confirmation
    
    app_id = "01999abc-1234-5678-9abc-def012345678"
    app_data = {"name": "Test App"}
    
    with patch('builtins.input', side_effect=KeyboardInterrupt):
        result = prompt_confirmation(app_id, app_data)
        assert result is False

