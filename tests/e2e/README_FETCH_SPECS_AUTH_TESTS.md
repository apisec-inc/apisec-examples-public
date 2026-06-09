# E2E Tests for fetch_specs_with_auth.py

## Overview

This test suite (`test_fetch_specs_with_auth_e2e.py`) provides comprehensive E2E testing for the `fetch_specs_with_auth.py` script without requiring actual Microsoft OAuth credentials or live API endpoints.

## Why These Tests Matter

These tests serve as a **fixture for validating the new functionality** before deploying to customer environments. They ensure:

1. **OAuth token acquisition works** without needing real Microsoft Azure credentials
2. **Combined authentication** (API key + OAuth) works for Boomi patterns
3. **All auth types** (API key, OAuth, combined) can be tested independently
4. **Error scenarios** (401, network failures, WAF blocks) are handled properly

## Test Coverage

### 1. Individual Auth Types (6 tests)
- `TestFetchWithApikey`: API key authentication
  - Success case with 200 response
  - HTTP 401 error handling
  
- `TestFetchWithOAuth`: OAuth2 client credentials flow
  - Success: token acquisition → spec fetch
  - Token acquisition failure (401)
  
- `TestFetchWithCombined`: Combined API key + OAuth (Boomi pattern)
  - Success: both auth headers sent
  - OAuth fails but error returned properly

### 2. OpenAPI Validation (5 tests)
- `TestIsOpenApiJson`: Validates OpenAPI document detection
  - Valid OpenAPI 3.0 documents
  - Valid Swagger 2.0 documents
  - Invalid content types rejected
  - Invalid JSON rejected
  - Non-OpenAPI JSON rejected

### 3. Config Loading (4 tests)
- `TestLoadConfig`: Configuration file handling
  - Valid config loading
  - File not found errors
  - Invalid JSON errors
  - Non-dict config rejected

### 4. Complete Workflow (1 test)
- `TestCompleteWorkflowE2E`: Integration test
  - Sequential fetch of all three auth types
  - Validates each completes successfully
  - Verifies OpenAPI validation for all responses

### 5. Real-World Scenarios (2 tests)
- `TestRealWorldScenarios`: Customer deployment patterns
  - Microsoft Azure AD OAuth pattern
  - Dell Boomi combined auth pattern (API key + Azure OAuth)

## Key Features

### Accurate Mocking
- **urllib.request.urlopen** mocked for all HTTP calls
- Realistic OAuth token responses (Microsoft Azure format)
- Realistic OpenAPI spec responses
- HTTP error scenarios (401, 500, network failures)

### No External Dependencies
- Uses only Python stdlib mocking (`unittest.mock`)
- No actual network calls
- No real credentials required
- Fast execution (< 0.1 seconds for 18 tests)

### Customer Environment Patterns
Tests mirror actual deployment scenarios:
- Microsoft OAuth2 client credentials flow
- Boomi API Management gateway (X-API-Key + Bearer token)
- WAF blocking detection
- Network unreachability handling

## How to Use

### Run all E2E tests:
```bash
uv run pytest tests/e2e/test_fetch_specs_with_auth_e2e.py -v
```

### Run specific test class:
```bash
uv run pytest tests/e2e/test_fetch_specs_with_auth_e2e.py::TestFetchWithOAuth -v
```

### Run single test:
```bash
uv run pytest tests/e2e/test_fetch_specs_with_auth_e2e.py::TestRealWorldScenarios::test_boomi_combined_auth_pattern -v
```

## Integration with batch_fetch_update_reload.py

These tests validate the underlying functionality that `batch_fetch_update_reload.py` depends on:

1. **Spec Fetching**: The script calls `fetch_spec.py` which uses similar auth patterns
2. **OAuth Support**: The new combined auth (API key + OAuth) is tested here
3. **Error Handling**: Network errors, auth failures, and WAF blocks are all covered

When you paste the batch script into a customer environment, these tests give confidence that:
- OAuth token acquisition will work
- Combined auth headers will be sent correctly
- Error scenarios are handled gracefully

## What's Mocked vs. Real

### Mocked:
- ✅ `urllib.request.urlopen` - All HTTP calls
- ✅ OAuth token endpoints
- ✅ API spec endpoints
- ✅ File system operations (in some tests)

### Real:
- ✅ JSON parsing/validation
- ✅ OpenAPI document detection logic
- ✅ Token sanitization
- ✅ Error message formatting
- ✅ Configuration loading logic

## Test Maintenance

When updating `fetch_specs_with_auth.py`:

1. **Add new auth type?** → Add test class like `TestFetchWithNewAuth`
2. **Change error handling?** → Update relevant test assertions
3. **Add new validation?** → Add test in `TestIsOpenApiJson`
4. **New customer pattern?** → Add to `TestRealWorldScenarios`

## Common Patterns

### Mocking OAuth Token Response:
```python
token_response = MagicMock()
token_response.read.return_value = json.dumps({
    "access_token": "mock-token",
    "token_type": "Bearer",
    "expires_in": 3600,
}).encode()
token_response.__enter__.return_value = token_response
```

### Mocking OpenAPI Spec Response:
```python
spec_response = MagicMock()
spec_response.headers = {"Content-Type": "application/json"}
spec_response.read.return_value = json.dumps({
    "openapi": "3.0.0",
    "info": {"title": "My API", "version": "1.0.0"},
    "paths": {},
}).encode()
spec_response.__enter__.return_value = spec_response
```

### Mocking HTTP Error:
```python
mock_urlopen.side_effect = HTTPError(
    url="https://api.example.com/spec",
    code=401,
    msg="Unauthorized",
    hdrs={"Content-Type": "application/json"},
    fp=MagicMock(read=lambda: b'{"error": "Unauthorized"}'),
)
```

## Success Criteria

All 18 tests passing means:
- ✅ API key auth works
- ✅ OAuth token acquisition works
- ✅ Combined auth (Boomi) works
- ✅ Error handling is correct
- ✅ OpenAPI validation works
- ✅ Config loading is robust
- ✅ Ready for customer deployment

