"""E2E tests for fetch_specs_with_auth.py with complete workflow mocking.

Why: Validates the complete fetch_specs_with_auth workflow including OAuth token
acquisition, combined authentication (API key + OAuth), and spec downloading without
requiring actual Microsoft OAuth credentials or live API endpoints.

This test serves as a fixture for validating the script works correctly when deployed
to customer environments.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from unittest.mock import Mock, patch, MagicMock
from urllib.error import HTTPError, URLError

import pytest

# Add scripts to path
SCRIPTS_DIR = Path(__file__).resolve().parents[2] / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from fetch_specs_with_auth import (
    fetch_with_apikey,
    fetch_with_combined,
    fetch_with_oauth,
    is_openapi_json,
    load_config,
    main,
)


class TestFetchWithApikey:
    """Test API key authentication without network calls."""

    @patch("urllib.request.urlopen")
    def test_fetch_with_apikey_success(self, mock_urlopen):
        """Test successful spec fetch with API key."""
        # Mock successful response
        mock_response = MagicMock()
        mock_response.getcode.return_value = 200
        mock_response.headers.items.return_value = [
            ("Content-Type", "application/json"),
        ]
        mock_response.read.return_value = json.dumps({
            "openapi": "3.0.0",
            "info": {"title": "Test API", "version": "1.0.0"},
            "paths": {},
        }).encode()
        mock_response.__enter__.return_value = mock_response
        mock_urlopen.return_value = mock_response

        status, headers, body = fetch_with_apikey(
            "https://api.example.com/openapi.json",
            "test-api-key-12345",
            "test-correlation-id",
        )

        assert status == 200
        assert "application/json" in headers.get("Content-Type", "")
        assert "openapi" in body
        
        # Verify API key was sent
        call_args = mock_urlopen.call_args
        request = call_args[0][0]
        assert request.get_header("X-api-key") == "test-api-key-12345"

    @patch("urllib.request.urlopen")
    def test_fetch_with_apikey_http_error(self, mock_urlopen):
        """Test API key fetch with HTTP 401 error."""
        # Mock HTTP error
        mock_response = MagicMock()
        mock_response.headers = {"Content-Type": "application/json"}
        mock_response.read.return_value = b'{"error": "Unauthorized"}'
        
        mock_urlopen.side_effect = HTTPError(
            url="https://api.example.com/openapi.json",
            code=401,
            msg="Unauthorized",
            hdrs=mock_response.headers,
            fp=mock_response,
        )

        status, headers, body = fetch_with_apikey(
            "https://api.example.com/openapi.json",
            "invalid-api-key",
            "test-correlation-id",
        )

        assert status == 401
        assert "Unauthorized" in body or "error" in body


class TestFetchWithOAuth:
    """Test OAuth2 client credentials flow without Microsoft credentials."""

    @patch("urllib.request.urlopen")
    def test_fetch_with_oauth_success(self, mock_urlopen):
        """Test successful spec fetch with OAuth token acquisition."""
        # Mock OAuth token response
        token_response = MagicMock()
        token_response.getcode.return_value = 200
        token_response.read.return_value = json.dumps({
            "access_token": "mock-oauth-token-abc123xyz",
            "token_type": "Bearer",
            "expires_in": 3600,
        }).encode()
        token_response.headers.items.return_value = [
            ("Content-Type", "application/json"),
        ]
        token_response.__enter__.return_value = token_response

        # Mock API spec response
        spec_response = MagicMock()
        spec_response.getcode.return_value = 200
        spec_response.headers.items.return_value = [
            ("Content-Type", "application/json"),
        ]
        spec_response.read.return_value = json.dumps({
            "openapi": "3.0.0",
            "info": {"title": "Protected API", "version": "1.0.0"},
            "paths": {"/users": {"get": {"summary": "List users"}}},
        }).encode()
        spec_response.__enter__.return_value = spec_response

        # First call returns token, second call returns spec
        mock_urlopen.side_effect = [token_response, spec_response]

        status, headers, body = fetch_with_oauth(
            "https://api.example.com/openapi.json",
            "mock-client-id",
            "mock-client-secret",
            "api://default/.default",
            "https://oauth.example.com/token",
            "test-correlation-id",
        )

        assert status == 200
        assert "openapi" in body
        assert "Protected API" in body
        
        # Verify token endpoint was called first
        assert mock_urlopen.call_count == 2
        # Verify first call was to token endpoint
        first_call_request = mock_urlopen.call_args_list[0][0][0]
        assert first_call_request.full_url == "https://oauth.example.com/token"

    @patch("urllib.request.urlopen")
    def test_fetch_with_oauth_token_failure(self, mock_urlopen):
        """Test OAuth fetch when token acquisition fails."""
        # Mock OAuth token error
        mock_response = MagicMock()
        mock_response.headers = {"Content-Type": "application/json"}
        mock_response.read.return_value = b'{"error": "invalid_client"}'
        
        mock_urlopen.side_effect = HTTPError(
            url="https://oauth.example.com/token",
            code=401,
            msg="Unauthorized",
            hdrs=mock_response.headers,
            fp=mock_response,
        )

        status, headers, body = fetch_with_oauth(
            "https://api.example.com/openapi.json",
            "invalid-client-id",
            "invalid-client-secret",
            "api://default/.default",
            "https://oauth.example.com/token",
            "test-correlation-id",
        )

        assert status == 401
        assert "invalid_client" in body or "Unauthorized" in body


class TestFetchWithCombined:
    """Test combined API key + OAuth authentication (Microsoft Boomi pattern)."""

    @patch("urllib.request.urlopen")
    def test_fetch_with_combined_success(self, mock_urlopen):
        """Test successful spec fetch with both API key and OAuth token."""
        # Mock OAuth token response
        token_response = MagicMock()
        token_response.read.return_value = json.dumps({
            "access_token": "mock-combined-token-xyz789",
            "token_type": "Bearer",
            "expires_in": 3600,
        }).encode()
        token_response.__enter__.return_value = token_response

        # Mock API spec response with both auth headers
        spec_response = MagicMock()
        spec_response.headers = {"Content-Type": "application/json"}
        spec_response.read.return_value = json.dumps({
            "openapi": "3.0.0",
            "info": {"title": "Boomi Protected API", "version": "1.0.0"},
            "paths": {
                "/integrations": {"get": {"summary": "List integrations"}},
            },
        }).encode()
        spec_response.__enter__.return_value = spec_response

        # First call returns token, second call returns spec
        mock_urlopen.side_effect = [token_response, spec_response]

        status, headers, body = fetch_with_combined(
            "https://boomi.example.com/api/openapi.json",
            "boomi-api-key-12345",
            "azure-client-id",
            "azure-client-secret",
            "api://boomi/.default",
            "https://login.microsoftonline.com/tenant-guid/oauth2/v2.0/token",
            "test-correlation-id",
        )

        assert status == 200
        assert "openapi" in body
        assert "Boomi Protected API" in body
        
        # Verify both token acquisition and spec fetch happened
        assert mock_urlopen.call_count == 2

    @patch("urllib.request.urlopen")
    def test_fetch_with_combined_oauth_fails_but_continues(self, mock_urlopen):
        """Test combined auth when OAuth fails - should still return error."""
        # Mock OAuth token failure
        mock_response = MagicMock()
        mock_response.read.return_value = b'{"error": "invalid_client"}'
        
        mock_urlopen.side_effect = HTTPError(
            url="https://login.microsoftonline.com/tenant/oauth2/v2.0/token",
            code=401,
            msg="Unauthorized",
            hdrs={"Content-Type": "application/json"},
            fp=mock_response,
        )

        status, headers, body = fetch_with_combined(
            "https://boomi.example.com/api/openapi.json",
            "boomi-api-key-12345",
            "invalid-client-id",
            "invalid-client-secret",
            "api://boomi/.default",
            "https://login.microsoftonline.com/tenant/oauth2/v2.0/token",
            "test-correlation-id",
        )

        assert status == 401
        # Should fail at OAuth stage, not proceed to spec fetch


class TestIsOpenApiJson:
    """Test OpenAPI JSON validation."""

    def test_is_openapi_json_valid_openapi3(self):
        """Test valid OpenAPI 3.0 document detection."""
        body = json.dumps({
            "openapi": "3.0.0",
            "info": {"title": "Test API", "version": "1.0.0"},
            "paths": {},
        })
        headers = {"Content-Type": "application/json"}

        is_valid, reason = is_openapi_json(200, headers, body)

        assert is_valid is True
        assert reason == "ok"

    def test_is_openapi_json_valid_swagger2(self):
        """Test valid Swagger 2.0 document detection."""
        body = json.dumps({
            "swagger": "2.0",
            "info": {"title": "Legacy API", "version": "1.0.0"},
            "paths": {},
        })
        headers = {"Content-Type": "application/json; charset=utf-8"}

        is_valid, reason = is_openapi_json(200, headers, body)

        assert is_valid is True
        assert reason == "ok"

    def test_is_openapi_json_invalid_content_type(self):
        """Test rejection of non-JSON content type."""
        body = "<html>Not JSON</html>"
        headers = {"Content-Type": "text/html"}

        is_valid, reason = is_openapi_json(200, headers, body)

        assert is_valid is False
        assert "content-type" in reason.lower()

    def test_is_openapi_json_invalid_json(self):
        """Test rejection of invalid JSON."""
        body = "{ invalid json }"
        headers = {"Content-Type": "application/json"}

        is_valid, reason = is_openapi_json(200, headers, body)

        assert is_valid is False
        assert "invalid JSON" in reason

    def test_is_openapi_json_not_openapi_document(self):
        """Test rejection of valid JSON that's not an OpenAPI document."""
        body = json.dumps({"error": "Not found", "status": 404})
        headers = {"Content-Type": "application/json"}

        is_valid, reason = is_openapi_json(200, headers, body)

        assert is_valid is False
        assert "not an OpenAPI document" in reason


class TestLoadConfig:
    """Test config file loading and validation."""

    def test_load_config_valid_file(self, tmp_path):
        """Test loading valid configuration file."""
        config_data = {
            "api": [
                {
                    "apiURL": "https://api1.example.com/openapi.json",
                    "authType": "apikey",
                    "x-api-key": "test-key-1",
                },
                {
                    "apiURL": "https://api2.example.com/openapi.json",
                    "authType": "oauth",
                    "clientId": "client-123",
                    "clientSecret": "secret-456",
                    "scope": "api://default/.default",
                },
            ]
        }

        config_file = tmp_path / "importAPI.json"
        config_file.write_text(json.dumps(config_data))

        result = load_config(config_file, "test-correlation-id")

        assert "api" in result
        assert len(result["api"]) == 2
        assert result["api"][0]["authType"] == "apikey"
        assert result["api"][1]["authType"] == "oauth"

    def test_load_config_file_not_found(self, tmp_path):
        """Test loading non-existent config file."""
        nonexistent = tmp_path / "nonexistent.json"

        with pytest.raises(SystemExit) as exc_info:
            load_config(nonexistent, "test-correlation-id")

        assert exc_info.value.code == 2

    def test_load_config_invalid_json(self, tmp_path):
        """Test loading config file with invalid JSON."""
        config_file = tmp_path / "invalid.json"
        config_file.write_text("{ invalid json }")

        with pytest.raises(SystemExit) as exc_info:
            load_config(config_file, "test-correlation-id")

        assert exc_info.value.code == 2

    def test_load_config_not_dict(self, tmp_path):
        """Test loading config file that's not a JSON object."""
        config_file = tmp_path / "array.json"
        config_file.write_text(json.dumps(["not", "a", "dict"]))

        with pytest.raises(SystemExit) as exc_info:
            load_config(config_file, "test-correlation-id")

        assert exc_info.value.code == 2


class TestCompleteWorkflowE2E:
    """E2E test of complete fetch_specs_with_auth workflow.
    
    Note: These tests focus on integration points rather than testing main()
    directly, which requires extensive file system mocking.
    """

    @patch("urllib.request.urlopen")
    def test_sequential_fetch_all_auth_types(self, mock_urlopen):
        """Test fetching specs with all three auth types sequentially.
        
        Why: Validates the complete auth flow for all types without needing
        to mock the entire main() execution flow.
        """
        # Test 1: API Key
        apikey_response = MagicMock()
        apikey_response.getcode.return_value = 200
        apikey_response.headers.items.return_value = [("Content-Type", "application/json")]
        apikey_response.read.return_value = json.dumps({
            "openapi": "3.0.0",
            "info": {"title": "API Key API", "version": "1.0.0"},
            "paths": {},
        }).encode()
        apikey_response.__enter__.return_value = apikey_response
        mock_urlopen.return_value = apikey_response

        status1, headers1, body1 = fetch_with_apikey(
            "https://api1.example.com/openapi.json",
            "test-api-key",
            "corr-id-1",
        )

        assert status1 == 200
        assert "API Key API" in body1
        is_valid1, _ = is_openapi_json(status1, headers1, body1)
        assert is_valid1 is True

        # Test 2: OAuth
        token_response = MagicMock()
        token_response.getcode.return_value = 200
        token_response.headers.items.return_value = [("Content-Type", "application/json")]
        token_response.read.return_value = json.dumps({
            "access_token": "mock-token",
            "token_type": "Bearer",
            "expires_in": 3600,
        }).encode()
        token_response.__enter__.return_value = token_response

        spec_response = MagicMock()
        spec_response.getcode.return_value = 200
        spec_response.headers.items.return_value = [("Content-Type", "application/json")]
        spec_response.read.return_value = json.dumps({
            "openapi": "3.0.0",
            "info": {"title": "OAuth API", "version": "2.0.0"},
            "paths": {},
        }).encode()
        spec_response.__enter__.return_value = spec_response

        mock_urlopen.side_effect = [token_response, spec_response]

        status2, headers2, body2 = fetch_with_oauth(
            "https://api2.example.com/openapi.json",
            "client-id",
            "client-secret",
            "scope",
            "https://oauth.example.com/token",
            "corr-id-2",
        )

        assert status2 == 200
        assert "OAuth API" in body2
        is_valid2, _ = is_openapi_json(status2, headers2, body2)
        assert is_valid2 is True

        # Test 3: Combined (Boomi)
        combined_token = MagicMock()
        combined_token.read.return_value = json.dumps({
            "access_token": "combined-token",
            "token_type": "Bearer",
            "expires_in": 3600,
        }).encode()
        combined_token.__enter__.return_value = combined_token

        combined_spec = MagicMock()
        combined_spec.headers = {"Content-Type": "application/json"}
        combined_spec.read.return_value = json.dumps({
            "openapi": "3.0.0",
            "info": {"title": "Boomi API", "version": "3.0.0"},
            "paths": {},
        }).encode()
        combined_spec.__enter__.return_value = combined_spec

        mock_urlopen.side_effect = [combined_token, combined_spec]

        status3, headers3, body3 = fetch_with_combined(
            "https://boomi.example.com/openapi.json",
            "boomi-api-key",
            "azure-client",
            "azure-secret",
            "scope",
            "https://login.microsoftonline.com/tenant/oauth2/v2.0/token",
            "corr-id-3",
        )

        assert status3 == 200
        assert "Boomi API" in body3
        is_valid3, _ = is_openapi_json(status3, headers3, body3)
        assert is_valid3 is True


class TestRealWorldScenarios:
    """Test realistic customer deployment scenarios."""

    @patch("urllib.request.urlopen")
    def test_microsoft_azure_oauth_pattern(self, mock_urlopen):
        """Test Microsoft Azure AD OAuth2 client credentials pattern.
        
        Why: Common customer auth pattern for Boomi and API Management.
        """
        # Mock Microsoft token endpoint response
        token_response = MagicMock()
        token_response.getcode.return_value = 200
        token_response.headers.items.return_value = [
            ("Content-Type", "application/json"),
        ]
        token_response.read.return_value = json.dumps({
            "token_type": "Bearer",
            "expires_in": "3599",
            "ext_expires_in": "3599",
            "access_token": "eyJ0eXAiOiJKV1QiLCJhbGci...mock-jwt-token",
        }).encode()
        token_response.__enter__.return_value = token_response

        # Mock API gateway response
        api_response = MagicMock()
        api_response.getcode.return_value = 200
        api_response.headers.items.return_value = [
            ("Content-Type", "application/json; charset=utf-8"),
        ]
        api_response.read.return_value = json.dumps({
            "openapi": "3.1.0",
            "info": {
                "title": "Customer Integration API",
                "version": "v1",
                "description": "Integration endpoints for partner systems",
            },
            "paths": {
                "/api/v1/customers": {
                    "get": {"summary": "List customers", "operationId": "listCustomers"},
                },
            },
        }).encode()
        api_response.__enter__.return_value = api_response

        mock_urlopen.side_effect = [token_response, api_response]

        # Execute: Fetch with real-world Microsoft OAuth pattern
        status, headers, body = fetch_with_oauth(
            "https://customer-api.example.com/api/v1/openapi.json",
            "a1b2c3d4-e5f6-7890-abcd-ef1234567890",  # Realistic client ID
            "client_secret_value_abc123",  # Realistic secret
            "api://customer-api/.default",  # Realistic scope
            "https://login.microsoftonline.com/12345678-abcd-ef01-2345-6789abcdef01/oauth2/v2.0/token",
            "test-correlation-id",
        )

        assert status == 200
        assert "Customer Integration API" in body
        assert mock_urlopen.call_count == 2

    @patch("urllib.request.urlopen")
    def test_boomi_combined_auth_pattern(self, mock_urlopen):
        """Test Dell Boomi combined API key + Azure OAuth pattern.
        
        Why: Specific customer requirement for Boomi API Management gateway.
        """
        # Mock Azure token
        token_response = MagicMock()
        token_response.read.return_value = json.dumps({
            "access_token": "mock-azure-ad-token-for-boomi",
            "token_type": "Bearer",
            "expires_in": 3600,
        }).encode()
        token_response.__enter__.return_value = token_response

        # Mock Boomi API gateway response (requires both X-API-Key and Bearer token)
        boomi_response = MagicMock()
        boomi_response.headers = {"Content-Type": "application/json"}
        boomi_response.read.return_value = json.dumps({
            "openapi": "3.0.0",
            "info": {
                "title": "Boomi Process API",
                "version": "1.0",
                "description": "Dell Boomi integration processes",
            },
            "paths": {
                "/processes": {"get": {"summary": "List processes"}},
                "/processes/{processId}/execute": {
                    "post": {"summary": "Execute process"},
                },
            },
        }).encode()
        boomi_response.__enter__.return_value = boomi_response

        mock_urlopen.side_effect = [token_response, boomi_response]

        # Execute: Combined auth (what new code supports)
        status, headers, body = fetch_with_combined(
            "https://boomi-gateway.customer.com/api/integration/openapi.json",
            "boomi-api-key-from-gateway-config",
            "azure-app-client-id",
            "azure-app-client-secret",
            "api://boomi-integration/.default",
            "https://login.microsoftonline.com/customer-tenant-id/oauth2/v2.0/token",
            "test-correlation-id",
        )

        assert status == 200
        assert "Boomi Process API" in body
        assert "/processes" in body

