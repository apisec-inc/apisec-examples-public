#!/usr/bin/env python3
"""Unit tests for fetch_specs_with_auth.py script."""

from __future__ import annotations

import json
import sys
from pathlib import Path
from unittest.mock import Mock, patch
from urllib.error import HTTPError, URLError

import pytest

# Add lib and scripts to path for imports
LIB_DIR = Path(__file__).resolve().parents[2] / "lib"
SCRIPTS_DIR = Path(__file__).resolve().parents[2] / "scripts"
sys.path.insert(0, str(LIB_DIR))
sys.path.insert(0, str(SCRIPTS_DIR))

# Import the script functions we want to test
from fetch_specs_with_auth import (
    fetch_with_apikey,
    fetch_with_oauth,
    is_openapi_json,
    load_config,
)


class TestLoadConfig:
    """Test config loading functionality."""

    def test_load_config_success(self, tmp_path: Path) -> None:
        """Test loading config successfully."""
        config_data = {
            "api": [
                {
                    "apiURL": "https://api.example.com/openapi.json",
                    "authType": "apikey",
                    "x-api-key": "secret123"
                }
            ]
        }
        config_file = tmp_path / "config.json"
        config_file.write_text(json.dumps(config_data))
        
        result = load_config(config_file, "test-correlation-id")
        assert result == config_data

    def test_load_config_file_not_found(self, tmp_path: Path) -> None:
        """Test loading config with non-existent file."""
        config_file = tmp_path / "nonexistent.json"
        
        with pytest.raises(SystemExit) as exc_info:
            load_config(config_file, "test-correlation-id")
        
        assert exc_info.value.code == 2

    def test_load_config_invalid_json(self, tmp_path: Path) -> None:
        """Test loading config with invalid JSON."""
        config_file = tmp_path / "invalid.json"
        config_file.write_text("{ invalid json }")
        
        with pytest.raises(SystemExit) as exc_info:
            load_config(config_file, "test-correlation-id")
        
        assert exc_info.value.code == 2

    def test_load_config_non_dict(self, tmp_path: Path) -> None:
        """Test loading config with non-dict JSON."""
        config_file = tmp_path / "config.json"
        config_file.write_text(json.dumps(["not", "a", "dict"]))
        
        with pytest.raises(SystemExit) as exc_info:
            load_config(config_file, "test-correlation-id")
        
        assert exc_info.value.code == 2

    def test_load_config_empty_dict(self, tmp_path: Path) -> None:
        """Test loading config with empty dict."""
        config_file = tmp_path / "config.json"
        config_file.write_text(json.dumps({}))
        
        result = load_config(config_file, "test-correlation-id")
        assert result == {}


class TestFetchWithApikey:
    """Test API key authentication functionality."""

    def test_fetch_with_apikey_success(self) -> None:
        """Test successful API key fetch."""
        url = "https://api.example.com/openapi.json"
        api_key = "secret123"
        correlation_id = "test-correlation-id"
        
        # Mock successful response
        mock_response = Mock()
        mock_response.getcode.return_value = 200
        mock_response.headers = {"Content-Type": "application/json"}
        mock_response.read.return_value = b'{"openapi": "3.0.0"}'
        mock_response.__enter__ = Mock(return_value=mock_response)
        mock_response.__exit__ = Mock(return_value=None)
        
        with patch("urllib.request.urlopen", return_value=mock_response):
            status, headers, body = fetch_with_apikey(url, api_key, correlation_id)
            
            assert status == 200
            assert "Content-Type" in headers
            assert body == '{"openapi": "3.0.0"}'

    def test_fetch_with_apikey_http_error(self) -> None:
        """Test API key fetch with HTTP error."""
        url = "https://api.example.com/openapi.json"
        api_key = "secret123"
        correlation_id = "test-correlation-id"
        
        # Mock HTTP error
        mock_error = HTTPError(url, 404, "Not Found", {}, None)
        mock_error.headers = {"Content-Type": "application/json"}
        mock_error.read = lambda: b'{"error": "Not Found"}'
        
        with patch("urllib.request.urlopen", side_effect=mock_error):
            status, headers, body = fetch_with_apikey(url, api_key, correlation_id)
            
            assert status == 404
            assert "Content-Type" in headers
            assert body == '{"error": "Not Found"}'

    def test_fetch_with_apikey_url_error(self) -> None:
        """Test API key fetch with URL error."""
        url = "https://api.example.com/openapi.json"
        api_key = "secret123"
        correlation_id = "test-correlation-id"
        
        # Mock URL error
        mock_error = URLError("Connection refused")
        
        with patch("urllib.request.urlopen", side_effect=mock_error):
            status, headers, body = fetch_with_apikey(url, api_key, correlation_id)
            
            assert status == 0
            assert headers == {}
            assert body == "Connection refused"

    def test_fetch_with_apikey_headers(self) -> None:
        """Test API key fetch headers are set correctly."""
        url = "https://api.example.com/openapi.json"
        api_key = "secret123"
        correlation_id = "test-correlation-id"
        
        with patch("urllib.request.Request") as mock_request_class:
            mock_request = Mock()
            mock_request_class.return_value = mock_request
            
            # Mock response with context manager support and proper headers
            mock_response = Mock()
            mock_response.getcode.return_value = 200
            mock_response.headers = {"Content-Type": "application/json"}
            mock_response.read.return_value = b'{"openapi": "3.0.0"}'
            mock_response.__enter__ = Mock(return_value=mock_response)
            mock_response.__exit__ = Mock(return_value=None)
            
            with patch("urllib.request.urlopen", return_value=mock_response):
                fetch_with_apikey(url, api_key, correlation_id)
                
                # Verify headers were added
                assert mock_request.add_header.call_count == 3
                calls = mock_request.add_header.call_args_list
                
                # Check specific headers
                header_calls = [call[0] for call in calls]
                assert ("Accept", "application/json") in header_calls
                assert ("User-Agent", "standalone-boomi-loader/1.0") in header_calls
                assert ("X-API-Key", api_key) in header_calls


class TestFetchWithOauth:
    """Test OAuth authentication functionality."""

    def test_fetch_with_oauth_success(self) -> None:
        """Test successful OAuth fetch."""
        url = "https://api.example.com/openapi.json"
        client_id = "client123"
        client_secret = "secret123"
        scope = "api.read"
        token_url = "https://auth.example.com/token"
        correlation_id = "test-correlation-id"
        
        # Mock token response
        token_response = Mock()
        token_response.getcode.return_value = 200
        token_response.read.return_value = b'{"access_token": "token123", "token_type": "Bearer"}'
        token_response.headers = {"Content-Type": "application/json"}
        token_response.__enter__ = Mock(return_value=token_response)
        token_response.__exit__ = Mock(return_value=None)
        
        # Mock API response
        api_response = Mock()
        api_response.getcode.return_value = 200
        api_response.headers = {"Content-Type": "application/json"}
        api_response.read.return_value = b'{"openapi": "3.0.0"}'
        api_response.__enter__ = Mock(return_value=api_response)
        api_response.__exit__ = Mock(return_value=None)
        
        with patch("urllib.request.urlopen", side_effect=[token_response, api_response]):
            status, headers, body = fetch_with_oauth(url, client_id, client_secret, scope, token_url, correlation_id)
            
            assert status == 200
            assert "Content-Type" in headers
            assert body == '{"openapi": "3.0.0"}'

    def test_fetch_with_oauth_token_error(self) -> None:
        """Test OAuth fetch with token error."""
        url = "https://api.example.com/openapi.json"
        client_id = "client123"
        client_secret = "secret123"
        scope = "api.read"
        token_url = "https://auth.example.com/token"
        correlation_id = "test-correlation-id"
        
        # Mock token error
        token_error = HTTPError(token_url, 401, "Unauthorized", {}, None)
        token_error.headers = {"Content-Type": "application/json"}
        token_error.read = lambda: b'{"error": "invalid_client"}'
        
        with patch("urllib.request.urlopen", side_effect=token_error):
            status, headers, body = fetch_with_oauth(url, client_id, client_secret, scope, token_url, correlation_id)
            
            assert status == 401
            assert body == '{"error": "invalid_client"}'

    def test_fetch_with_oauth_no_access_token(self) -> None:
        """Test OAuth fetch with no access token in response."""
        url = "https://api.example.com/openapi.json"
        client_id = "client123"
        client_secret = "secret123"
        scope = "api.read"
        token_url = "https://auth.example.com/token"
        correlation_id = "test-correlation-id"
        
        # Mock token response without access_token
        token_response = Mock()
        token_response.getcode.return_value = 200
        token_response.read.return_value = b'{"token_type": "Bearer"}'
        token_response.headers = {"Content-Type": "application/json"}
        token_response.__enter__ = Mock(return_value=token_response)
        token_response.__exit__ = Mock(return_value=None)
        
        with patch("urllib.request.urlopen", return_value=token_response):
            status, headers, body = fetch_with_oauth(url, client_id, client_secret, scope, token_url, correlation_id)
            
            assert status == 200
            assert body == "No access_token in OAuth response"

    def test_fetch_with_oauth_api_error(self) -> None:
        """Test OAuth fetch with API error."""
        url = "https://api.example.com/openapi.json"
        client_id = "client123"
        client_secret = "secret123"
        scope = "api.read"
        token_url = "https://auth.example.com/token"
        correlation_id = "test-correlation-id"
        
        # Mock successful token response
        token_response = Mock()
        token_response.getcode.return_value = 200
        token_response.read.return_value = b'{"access_token": "token123", "token_type": "Bearer"}'
        token_response.headers = {"Content-Type": "application/json"}
        token_response.__enter__ = Mock(return_value=token_response)
        token_response.__exit__ = Mock(return_value=None)
        
        # Mock API error
        api_error = HTTPError(url, 403, "Forbidden", {}, None)
        api_error.headers = {"Content-Type": "application/json"}
        api_error.read = lambda: b'{"error": "Forbidden"}'
        
        with patch("urllib.request.urlopen", side_effect=[token_response, api_error]):
            status, headers, body = fetch_with_oauth(url, client_id, client_secret, scope, token_url, correlation_id)
            
            assert status == 403
            assert body == '{"error": "Forbidden"}'

    def test_fetch_with_oauth_token_url_encoding(self) -> None:
        """Test OAuth token request data encoding."""
        url = "https://api.example.com/openapi.json"
        client_id = "client123"
        client_secret = "secret123"
        scope = "api.read"
        token_url = "https://auth.example.com/token"
        correlation_id = "test-correlation-id"
        
        with patch("urllib.request.Request") as mock_request_class:
            mock_request = Mock()
            mock_request_class.return_value = mock_request
            
            # Mock response with context manager support and proper headers
            mock_response = Mock()
            mock_response.getcode.return_value = 200
            mock_response.headers = {"Content-Type": "application/json"}
            mock_response.read.return_value = b'{"access_token": "token123", "token_type": "Bearer"}'
            mock_response.__enter__ = Mock(return_value=mock_response)
            mock_response.__exit__ = Mock(return_value=None)
            
            with patch("urllib.request.urlopen", return_value=mock_response):
                fetch_with_oauth(url, client_id, client_secret, scope, token_url, correlation_id)
                
                # Verify token request was made with correct data
                assert mock_request_class.call_count == 2  # Token request + API request
                calls = mock_request_class.call_args_list
                
                # Check token request (first call)
                token_call = calls[0]
                assert token_call[0][0] == token_url
                assert token_call[1]["data"] is not None  # URL-encoded data


class TestIsOpenapiJson:
    """Test OpenAPI JSON validation functionality."""

    def test_is_openapi_json_valid_openapi(self) -> None:
        """Test validation with valid OpenAPI spec."""
        headers = {"Content-Type": "application/json"}
        body = '{"openapi": "3.0.0", "info": {"title": "Test API"}}'
        
        is_valid, reason = is_openapi_json(200, headers, body)
        
        assert is_valid is True
        assert reason == "ok"

    def test_is_openapi_json_valid_swagger(self) -> None:
        """Test validation with valid Swagger spec."""
        headers = {"Content-Type": "application/json"}
        body = '{"swagger": "2.0", "info": {"title": "Test API"}}'
        
        is_valid, reason = is_openapi_json(200, headers, body)
        
        assert is_valid is True
        assert reason == "ok"

    def test_is_openapi_json_invalid_content_type(self) -> None:
        """Test validation with invalid content type."""
        headers = {"Content-Type": "text/html"}
        body = '{"openapi": "3.0.0"}'
        
        is_valid, reason = is_openapi_json(200, headers, body)
        
        assert is_valid is False
        assert "unexpected content-type" in reason

    def test_is_openapi_json_invalid_json(self) -> None:
        """Test validation with invalid JSON."""
        headers = {"Content-Type": "application/json"}
        body = '{"openapi": "3.0.0"'  # Missing closing brace
        
        is_valid, reason = is_openapi_json(200, headers, body)
        
        assert is_valid is False
        assert reason == "invalid JSON"

    def test_is_openapi_json_not_openapi(self) -> None:
        """Test validation with valid JSON but not OpenAPI."""
        headers = {"Content-Type": "application/json"}
        body = '{"name": "Test API", "version": "1.0.0"}'
        
        is_valid, reason = is_openapi_json(200, headers, body)
        
        assert is_valid is False
        assert reason == "not an OpenAPI document"

    def test_is_openapi_json_empty_body(self) -> None:
        """Test validation with empty body."""
        headers = {"Content-Type": "application/json"}
        body = ""
        
        is_valid, reason = is_openapi_json(200, headers, body)
        
        assert is_valid is False
        assert reason == "invalid JSON"

    def test_is_openapi_json_array_body(self) -> None:
        """Test validation with array body."""
        headers = {"Content-Type": "application/json"}
        body = '[{"name": "Test API"}]'
        
        is_valid, reason = is_openapi_json(200, headers, body)
        
        assert is_valid is False
        assert reason == "not an OpenAPI document"


class TestMainFunction:
    """Test main function functionality."""

    def test_main_success(self, tmp_path: Path) -> None:
        """Test main function with successful execution."""
        config_data = {
            "api": [
                {
                    "apiURL": "https://api.example.com/openapi.json",
                    "authType": "apikey",
                    "x-api-key": "secret123"
                }
            ]
        }
        config_file = tmp_path / "config.json"
        config_file.write_text(json.dumps(config_data))
        
        with patch("sys.argv", ["fetch_specs_with_auth.py", "--config", str(config_file)]):
            with patch("fetch_specs_with_auth.fetch_with_apikey", return_value=(200, {}, '{"openapi": "3.0.0"}')):
                with patch("fetch_specs_with_auth.is_openapi_json", return_value=(True, "ok")):
                    with patch("pathlib.Path.write_text"):
                        with patch("pathlib.Path.stat") as mock_stat:
                            # Create a mock stat result
                            mock_stat_result = Mock()
                            mock_stat_result.st_size = 1024
                            mock_stat.return_value = mock_stat_result
                            with patch("fetch_specs_with_auth.ok_json") as mock_ok_json:
                                with patch("fetch_specs_with_auth.ensure_output_dir") as mock_ensure_output:
                                    mock_ensure_output.return_value = tmp_path / "output"
                                    from fetch_specs_with_auth import main
                                    main()  # main() doesn't return a value, it calls ok_json()
                                    
                                    # Verify ok_json was called
                                    mock_ok_json.assert_called_once()

    def test_main_no_api_entries(self, tmp_path: Path) -> None:
        """Test main function with no API entries."""
        config_data = {"api": []}
        config_file = tmp_path / "config.json"
        config_file.write_text(json.dumps(config_data))
        
        with patch("sys.argv", ["fetch_specs_with_auth.py", "--config", str(config_file)]):
            with patch("fetch_specs_with_auth.err_json") as mock_err_json:
                from fetch_specs_with_auth import main
                main()  # main() doesn't return a value, it calls err_json()
                
                # Verify err_json was called with exit code 2
                mock_err_json.assert_called_once()
                call_args = mock_err_json.call_args
                assert call_args[1]["exit_code"] == 2

    def test_main_mixed_results(self, tmp_path: Path) -> None:
        """Test main function with mixed success/failure results."""
        config_data = {
            "api": [
                {
                    "apiURL": "https://api.example.com/openapi.json",
                    "authType": "apikey",
                    "x-api-key": "secret123"
                },
                {
                    "apiURL": "https://api.example.com/invalid.json",
                    "authType": "apikey",
                    "x-api-key": "secret123"
                }
            ]
        }
        config_file = tmp_path / "config.json"
        config_file.write_text(json.dumps(config_data))
        
        with patch("sys.argv", ["fetch_specs_with_auth.py", "--config", str(config_file)]):
            with patch("fetch_specs_with_auth.fetch_with_apikey", side_effect=[(200, {}, '{"openapi": "3.0.0"}'), (404, {}, '{"error": "Not Found"}')]):
                with patch("fetch_specs_with_auth.is_openapi_json", return_value=(True, "ok")):
                    with patch("pathlib.Path.write_text"):
                        with patch("pathlib.Path.stat") as mock_stat:
                            mock_stat_result = Mock()
                            mock_stat_result.st_size = 1024
                            mock_stat.return_value = mock_stat_result
                            with patch("fetch_specs_with_auth.ok_json") as mock_ok_json:
                                with patch("fetch_specs_with_auth.ensure_output_dir") as mock_ensure_output:
                                    mock_ensure_output.return_value = tmp_path / "output"
                                    from fetch_specs_with_auth import main
                                    main()  # main() doesn't return a value, it calls ok_json()
                                    
                                    # Verify ok_json was called (mixed results still call ok_json)
                                    mock_ok_json.assert_called_once()

    def test_main_all_failures(self, tmp_path: Path) -> None:
        """Test main function with all failures."""
        config_data = {
            "api": [
                {
                    "apiURL": "https://api.example.com/openapi.json",
                    "authType": "apikey",
                    "x-api-key": "secret123"
                }
            ]
        }
        config_file = tmp_path / "config.json"
        config_file.write_text(json.dumps(config_data))
        
        with patch("sys.argv", ["fetch_specs_with_auth.py", "--config", str(config_file)]):
            with patch("fetch_specs_with_auth.fetch_with_apikey", return_value=(404, {}, '{"error": "Not Found"}')):
                with patch("fetch_specs_with_auth.ok_json") as mock_ok_json:
                    from fetch_specs_with_auth import main
                    main()  # main() doesn't return a value, it calls ok_json()
                    
                    # Verify ok_json was called (all failures still call ok_json)
                    mock_ok_json.assert_called_once()

    def test_main_unsupported_auth_type(self, tmp_path: Path) -> None:
        """Test main function with unsupported auth type."""
        config_data = {
            "api": [
                {
                    "apiURL": "https://api.example.com/openapi.json",
                    "authType": "unsupported",
                    "x-api-key": "secret123"
                }
            ]
        }
        config_file = tmp_path / "config.json"
        config_file.write_text(json.dumps(config_data))
        
        with patch("sys.argv", ["fetch_specs_with_auth.py", "--config", str(config_file)]):
            with patch("fetch_specs_with_auth.ok_json") as mock_ok_json:
                from fetch_specs_with_auth import main
                main()  # main() doesn't return a value, it calls ok_json()
                
                # Verify ok_json was called (unsupported auth type still calls ok_json)
                mock_ok_json.assert_called_once()

    def test_main_oauth_success(self, tmp_path: Path) -> None:
        """Test main function with OAuth authentication."""
        config_data = {
            "api": [
                {
                    "apiURL": "https://api.example.com/openapi.json",
                    "authType": "oauth",
                    "clientId": "client123",
                    "clientSecret": "secret123",
                    "scope": "api.read"
                }
            ]
        }
        config_file = tmp_path / "config.json"
        config_file.write_text(json.dumps(config_data))
        
        with patch("sys.argv", ["fetch_specs_with_auth.py", "--config", str(config_file)]):
            with patch("fetch_specs_with_auth.fetch_with_oauth", return_value=(200, {}, '{"openapi": "3.0.0"}')):
                with patch("fetch_specs_with_auth.is_openapi_json", return_value=(True, "ok")):
                    with patch("pathlib.Path.write_text"):
                        with patch("pathlib.Path.stat") as mock_stat:
                            mock_stat_result = Mock()
                            mock_stat_result.st_size = 1024
                            mock_stat.return_value = mock_stat_result
                            with patch("fetch_specs_with_auth.ok_json") as mock_ok_json:
                                with patch("fetch_specs_with_auth.ensure_output_dir") as mock_ensure_output:
                                    mock_ensure_output.return_value = tmp_path / "output"
                                    from fetch_specs_with_auth import main
                                    main()  # main() doesn't return a value, it calls ok_json()
                                    
                                    # Verify ok_json was called
                                    mock_ok_json.assert_called_once()


class TestErrorHandling:
    """Test error handling functionality."""

    def test_fetch_exception_handling(self, tmp_path: Path) -> None:
        """Test exception handling during fetch."""
        config_data = {
            "api": [
                {
                    "apiURL": "https://api.example.com/openapi.json",
                    "authType": "apikey",
                    "x-api-key": "secret123"
                }
            ]
        }
        config_file = tmp_path / "config.json"
        config_file.write_text(json.dumps(config_data))
        
        with patch("sys.argv", ["fetch_specs_with_auth.py", "--config", str(config_file)]):
            with patch("fetch_specs_with_auth.fetch_with_apikey", side_effect=Exception("Network error")):
                with patch("fetch_specs_with_auth.ok_json") as mock_ok_json:
                    from fetch_specs_with_auth import main
                    main()  # main() doesn't return a value, it calls ok_json()
                    
                    # Verify ok_json was called (exception handling still calls ok_json)
                    mock_ok_json.assert_called_once()

    def test_config_loading_error(self, tmp_path: Path) -> None:
        """Test error handling for config loading."""
        config_file = tmp_path / "nonexistent.json"
        
        with patch("sys.argv", ["fetch_specs_with_auth.py", "--config", str(config_file)]):
            with patch("fetch_specs_with_auth.load_config", side_effect=SystemExit(2)):
                with patch("fetch_specs_with_auth.err_json") as mock_err_json:
                    from fetch_specs_with_auth import main
                    with pytest.raises(SystemExit) as exc_info:
                        main()  # main() should exit with code 2
                    
                    assert exc_info.value.code == 2

    def test_waf_blocked_detection(self, tmp_path: Path) -> None:
        """Test WAF blocked detection."""
        config_data = {
            "api": [
                {
                    "apiURL": "https://api.example.com/openapi.json",
                    "authType": "apikey",
                    "x-api-key": "secret123"
                }
            ]
        }
        config_file = tmp_path / "config.json"
        config_file.write_text(json.dumps(config_data))
        
        with patch("sys.argv", ["fetch_specs_with_auth.py", "--config", str(config_file)]):
            with patch("fetch_specs_with_auth.fetch_with_apikey", return_value=(500, {}, 'Web Page Blocked by WAF')):
                with patch("fetch_specs_with_auth.ok_json") as mock_ok_json:
                    from fetch_specs_with_auth import main
                    main()  # main() doesn't return a value, it calls ok_json()
                    
                    # Verify ok_json was called (WAF blocked still calls ok_json)
                    mock_ok_json.assert_called_once()


class TestFilenameGeneration:
    """Test filename generation functionality."""

    def test_filename_from_url_with_openapi_json(self) -> None:
        """Test filename generation from URL ending with openapi.json."""
        url = "https://api.example.com/v1/openapi.json"
        
        # Simulate filename generation logic
        if url.endswith("/openapi.json"):
            name = url.split("/")[-2]
        else:
            name = url.split("/")[-1].replace(".json", "")
        
        assert name == "v1"

    def test_filename_from_url_with_other_json(self) -> None:
        """Test filename generation from URL ending with other JSON file."""
        url = "https://api.example.com/v1/spec.json"
        
        # Simulate filename generation logic
        if url.endswith("/openapi.json"):
            name = url.split("/")[-2]
        else:
            name = url.split("/")[-1].replace(".json", "")
        
        assert name == "spec"

    def test_filename_from_url_without_extension(self) -> None:
        """Test filename generation from URL without extension."""
        url = "https://api.example.com/v1/spec"
        
        # Simulate filename generation logic
        if url.endswith("/openapi.json"):
            name = url.split("/")[-2]
        else:
            name = url.split("/")[-1].replace(".json", "")
        
        assert name == "spec"


if __name__ == "__main__":
    pytest.main([__file__])
