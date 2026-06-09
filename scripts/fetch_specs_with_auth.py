#!/usr/bin/env python3
"""Fetch OpenAPI specs from protected endpoints with authentication.

Why: Validate network access and authentication inside customer network by
attempting to fetch OpenAPI JSON from configured endpoints (e.g., Boomi, API gateways).

Usage:
  uv run python ./scripts/fetch_specs_with_auth.py \
    --config ./config/importAPI.json

  # Set OAuth token URL for your provider
  export OAUTH_TOKEN_URL="https://login.microsoftonline.com/your-tenant-guid/oauth2/v2.0/token"
  uv run python scripts/fetch_specs_with_auth.py \
    --config ./config/importAPI.json \
    --output-dir output/specs \
    --verbose

  # Or pass directly via command line
  uv run python scripts/fetch_specs_with_auth.py \
    --config ./config/importAPI.json \
    --oauth-token-url "https://your-oauth-provider.com/oauth2/token" \
    --verbose

Output:
  - JSON envelope to stdout (machine-readable result)
  - Operational logs to stderr (debugging)
  - Fetched specs saved to output/ directory
  - Receipt file in output/ with operation summary

Environment:
  APISEC_OUTPUT_DIR - Output directory (default: output/)
  LOG_LEVEL - Logging level (default: WARNING)
  OAUTH_TOKEN_URL - OAuth 2.0 token endpoint URL (required for OAuth entries)

Notes:
  - Uses urllib only (no external dependencies)
  - Supports apikey (X-API-Key) and oauth (client credentials, v2.0)
  - Requires network reachability to endpoints (VPN/allowlisting as needed)
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path
from typing import Any
from urllib import request as urllib_request
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode

# Add lib to path
LIB_DIR = Path(__file__).resolve().parents[1] / "lib"
if str(LIB_DIR) not in sys.path:
    sys.path.insert(0, str(LIB_DIR))
from centralize_logging import (
    get_logger,
    log_script_complete,
    log_script_error,
    log_script_start,
    new_correlation_id,
    sanitize_token,
    setup_logging,
)
from common import ensure_output_dir, err_json, get_env, ok_json, write_receipt

logger = get_logger(__name__)

SCRIPT_NAME = "fetch_specs_with_auth"
DEFAULT_OUTPUT_DIR = "output"


def load_config(config_file: Path, correlation_id: str) -> dict[str, Any]:
    """Load configuration from JSON file.
    
    Args:
        config_file: Path to configuration file
        correlation_id: Correlation ID for logging
        
    Returns:
        Configuration dictionary
        
    Raises:
        FileNotFoundError: If config file doesn't exist
        ValueError: If config file is invalid
    """
    logger.debug("loading_config", extra={
        "correlation_id": correlation_id,
        "config_file": str(config_file),
    })
    
    if not config_file.exists():
        logger.error("config_file_not_found", extra={
            "correlation_id": correlation_id,
            "config_file": str(config_file),
        })
        err_json(
            SCRIPT_NAME,
            code="config_not_found",
            message="Configuration file not found",
            why=f"File does not exist: {config_file}",
            suggestion="Verify the --config path points to a valid importAPI.json file",
            exit_code=2,
        )
    
    try:
        data = json.loads(config_file.read_text())
    except json.JSONDecodeError as e:
        logger.error("config_invalid_json", extra={
            "correlation_id": correlation_id,
            "config_file": str(config_file),
            "error": str(e),
        })
        err_json(
            SCRIPT_NAME,
            code="invalid_config",
            message="Configuration file contains invalid JSON",
            why=str(e),
            suggestion="Verify the config file is valid JSON format",
            exit_code=2,
        )
    
    if not isinstance(data, dict):
        logger.error("config_not_dict", extra={
            "correlation_id": correlation_id,
            "config_file": str(config_file),
            "type": type(data).__name__,
        })
        err_json(
            SCRIPT_NAME,
            code="invalid_config",
            message="Configuration file must contain a JSON object at top level",
            why=f"Got {type(data).__name__} instead of dict",
            suggestion="Ensure the config file has {...} format",
            exit_code=2,
        )
    
    logger.debug("config_loaded", extra={
        "correlation_id": correlation_id,
        "config_file": str(config_file),
    })
    
    return data


def fetch_with_apikey(url: str, api_key: str, correlation_id: str) -> tuple[int, dict[str, str], str]:
    """Fetch OpenAPI spec using API key authentication.
    
    Args:
        url: The URL to fetch
        api_key: The API key for authentication
        correlation_id: Correlation ID for logging
        
    Returns:
        Tuple of (status_code, headers, body)
    """
    logger.debug("fetch_with_apikey_started", extra={
        "correlation_id": correlation_id,
        "url": url,
        "api_key": sanitize_token(api_key),
    })
    
    req = urllib_request.Request(url)
    req.add_header("Accept", "application/json")
    req.add_header("User-Agent", "standalone-boomi-loader/1.0")
    req.add_header("X-API-Key", api_key)
    try:
        with urllib_request.urlopen(req, timeout=30) as resp:
            status = resp.getcode()
            headers = {k: v for k, v in resp.headers.items()}
            body = resp.read().decode("utf-8", errors="replace")
            logger.debug("fetch_with_apikey_completed", extra={
                "correlation_id": correlation_id,
                "url": url,
                "status_code": status,
            })
            return status, headers, body
    except HTTPError as e:
        logger.debug("fetch_with_apikey_http_error", extra={
            "correlation_id": correlation_id,
            "url": url,
            "status_code": e.code,
        })
        return e.code, dict(e.headers or {}), e.read().decode("utf-8", errors="replace")
    except URLError as e:  # noqa: BLE001
        logger.debug("fetch_with_apikey_url_error", extra={
            "correlation_id": correlation_id,
            "url": url,
            "error": str(e.reason),
        })
        return 0, {}, str(e.reason)


def fetch_with_combined(
    url: str, api_key: str, client_id: str, client_secret: str, scope: str, token_url: str, correlation_id: str
) -> tuple[int, dict[str, str], str]:
    """Fetch OpenAPI spec using both API key and OAuth2 authentication.
    
    Args:
        url: The URL to fetch
        api_key: The API key for authentication
        client_id: OAuth2 client ID
        client_secret: OAuth2 client secret
        scope: OAuth2 scope
        token_url: OAuth2 token endpoint URL
        correlation_id: Request correlation ID for tracing
        
    Returns:
        Tuple of (status_code, headers, body)
    """
    logger = get_logger(__name__)
    
    logger.debug("fetch_with_combined_started", extra={
        "correlation_id": correlation_id,
        "url": url,
        "client_id": client_id,
        "client_secret": sanitize_token(client_secret),
        "token_url": token_url,
        "scope": scope,
        "api_key": sanitize_token(api_key)
    })
    
    # First, get OAuth token
    token_data = {
        "grant_type": "client_credentials",
        "client_id": client_id,
        "client_secret": client_secret,
        "scope": scope,
    }
    
    try:
        token_request = urllib_request.Request(
            token_url,
            data=urlencode(token_data).encode(),
            headers={"Content-Type": "application/x-www-form-urlencoded"},
        )
        
        with urllib_request.urlopen(token_request, timeout=30) as token_response:
            token_result = json.loads(token_response.read().decode())
            access_token = token_result["access_token"]
            
        logger.debug("oauth_token_acquired", extra={
            "correlation_id": correlation_id,
            "token_url": token_url,
            "token": sanitize_token(access_token)
        })
        
    except HTTPError as e:
        logger.debug("oauth_token_http_error", extra={
            "correlation_id": correlation_id,
            "token_url": token_url,
            "status_code": e.code
        })
        return e.code, {}, e.read().decode()
    except Exception as e:
        logger.debug("oauth_token_error", extra={
            "correlation_id": correlation_id,
            "token_url": token_url,
            "error": str(e)
        })
        return 500, {}, str(e)
    
    # Now fetch the spec with both API key and OAuth token
    headers = {
        "X-API-Key": api_key,
        "Authorization": f"Bearer {access_token}",
        "Accept": "application/json",
        "User-Agent": "APIsec-Python-Scripts/1.0"
    }
    
    try:
        request = urllib_request.Request(url, headers=headers)
        with urllib_request.urlopen(request, timeout=30) as response:
            response_headers = dict(response.headers)
            body = response.read().decode()
            
        logger.debug("combined_auth_success", extra={
            "correlation_id": correlation_id,
            "url": url,
            "status_code": 200,
            "content_length": len(body)
        })
        
        return 200, response_headers, body
        
    except HTTPError as e:
        logger.debug("combined_auth_http_error", extra={
            "correlation_id": correlation_id,
            "url": url,
            "status_code": e.code
        })
        return e.code, dict(e.headers), e.read().decode()
    except Exception as e:
        logger.debug("combined_auth_error", extra={
            "correlation_id": correlation_id,
            "url": url,
            "error": str(e)
        })
        return 500, {}, str(e)


def fetch_with_oauth(
    url: str, client_id: str, client_secret: str, scope: str, token_url: str, correlation_id: str
) -> tuple[int, dict[str, str], str]:
    """Fetch OpenAPI spec using OAuth2 client credentials flow.
    
    Args:
        url: The URL to fetch
        client_id: OAuth client ID
        client_secret: OAuth client secret
        scope: OAuth scope
        token_url: OAuth token endpoint URL
        correlation_id: Correlation ID for logging
        
    Returns:
        Tuple of (status_code, headers, body)
    """
    logger.debug("fetch_with_oauth_started", extra={
        "correlation_id": correlation_id,
        "url": url,
        "client_id": client_id,
        "client_secret": sanitize_token(client_secret),
        "token_url": token_url,
        "scope": scope,
    })
    
    token_data = urlencode(
        {
            "grant_type": "client_credentials",
            "client_id": client_id,
            "client_secret": client_secret,
            "scope": scope,
        }
    ).encode()

    token_req = urllib_request.Request(token_url, data=token_data)
    token_req.add_header("Content-Type", "application/x-www-form-urlencoded")
    try:
        with urllib_request.urlopen(token_req, timeout=30) as resp:
            status = resp.getcode()
            body = resp.read().decode("utf-8", errors="replace")
            if status != 200:
                logger.debug("oauth_token_request_failed", extra={
                    "correlation_id": correlation_id,
                    "token_url": token_url,
                    "status_code": status,
                })
                return status, {k: v for k, v in resp.headers.items()}, body
            token_json = json.loads(body)
            access_token = token_json.get("access_token", "")
            if not access_token:
                logger.warning("oauth_no_access_token", extra={
                    "correlation_id": correlation_id,
                    "token_url": token_url,
                })
                return 200, {k: v for k, v in resp.headers.items()}, "No access_token in OAuth response"
            
            logger.debug("oauth_token_acquired", extra={
                "correlation_id": correlation_id,
                "token_url": token_url,
                "access_token": sanitize_token(access_token),
            })
    except HTTPError as e:
        logger.debug("oauth_token_http_error", extra={
            "correlation_id": correlation_id,
            "token_url": token_url,
            "status_code": e.code,
        })
        return e.code, dict(e.headers or {}), e.read().decode("utf-8", errors="replace")
    except URLError as e:  # noqa: BLE001
        logger.debug("oauth_token_url_error", extra={
            "correlation_id": correlation_id,
            "token_url": token_url,
            "error": str(e.reason),
        })
        return 0, {}, str(e.reason)

    api_req = urllib_request.Request(url)
    api_req.add_header("Accept", "application/json")
    api_req.add_header("User-Agent", "standalone-boomi-loader/1.0")
    api_req.add_header("Authorization", f"Bearer {access_token}")
    try:
        with urllib_request.urlopen(api_req, timeout=30) as resp:
            status = resp.getcode()
            headers = {k: v for k, v in resp.headers.items()}
            body = resp.read().decode("utf-8", errors="replace")
            logger.debug("fetch_with_oauth_completed", extra={
                "correlation_id": correlation_id,
                "url": url,
                "status_code": status,
            })
            return status, headers, body
    except HTTPError as e:
        logger.debug("fetch_with_oauth_http_error", extra={
            "correlation_id": correlation_id,
            "url": url,
            "status_code": e.code,
        })
        return e.code, dict(e.headers or {}), e.read().decode("utf-8", errors="replace")
    except URLError as e:  # noqa: BLE001
        logger.debug("fetch_with_oauth_url_error", extra={
            "correlation_id": correlation_id,
            "url": url,
            "error": str(e.reason),
        })
        return 0, {}, str(e.reason)


def is_openapi_json(status: int, headers: dict[str, str], body: str) -> tuple[bool, str]:
    ctype = headers.get("Content-Type", "")
    if "json" not in ctype.lower():
        return False, f"unexpected content-type: {ctype}"
    try:
        data = json.loads(body)
    except json.JSONDecodeError:
        return False, "invalid JSON"
    if isinstance(data, dict) and any(k in data for k in ("openapi", "swagger")):
        return True, "ok"
    return False, "not an OpenAPI document"


def main() -> None:
    """Main entry point for fetch_specs_with_auth script."""
    correlation_id = new_correlation_id()
    
    parser = argparse.ArgumentParser(
        description="Fetch OpenAPI specs from protected endpoints with authentication"
    )
    parser.add_argument("--config", required=True, help="Path to importAPI.json")
    parser.add_argument(
        "--output-dir",
        default="",
        help="Output directory for specs and receipts (default: output/)",
    )
    # Use OAuth token URL from environment or fail with clear error
    default_token_url = os.getenv("OAUTH_TOKEN_URL")
    if not default_token_url:
        # No default - force explicit configuration
        default_token_url = ""
    
    parser.add_argument(
        "--oauth-token-url",
        default=default_token_url,
        help="OAuth 2.0 token endpoint URL (required for OAuth entries)",
    )
    parser.add_argument("--verbose", action="store_true", help="Verbose logging")
    parser.add_argument("--debug", action="store_true", help="Debug logging")
    parser.add_argument(
        "--force",
        action="store_true",
        help="Bypass output path guard (allow writes outside repo)",
    )
    args = parser.parse_args()
    
    # Setup logging based on debug/verbose flags
    if args.debug:
        setup_logging(level="DEBUG")
    elif args.verbose:
        setup_logging(level="INFO")
    else:
        setup_logging()
    
    log_script_start(
        SCRIPT_NAME,
        correlation_id,
        [args.config, f"--verbose={args.verbose}", f"--debug={args.debug}"],
    )

    # Determine output directory
    output_dir_path = args.output_dir or get_env("APISEC_OUTPUT_DIR", DEFAULT_OUTPUT_DIR)
    out_dir = ensure_output_dir(output_dir_path, force=args.force)
    
    logger.info("output_directory_configured", extra={
        "correlation_id": correlation_id,
        "output_dir": str(out_dir),
    })
    
    cfg = load_config(Path(args.config), correlation_id)
    apis = cfg.get("api", [])
    if not isinstance(apis, list) or not apis:
        logger.error("no_api_entries_found", extra={
            "correlation_id": correlation_id,
            "config": args.config,
        })
        err_json(
            SCRIPT_NAME,
            code="invalid_config",
            message="No API entries found in configuration",
            why="Config file missing 'api' array or array is empty",
            suggestion="Ensure config file has an 'api' array with at least one entry",
            exit_code=2,
        )

    logger.info("api_entries_loaded", extra={
        "correlation_id": correlation_id,
        "entry_count": len(apis),
    })

    successes = 0
    failures = 0
    fetched_specs: list[dict[str, Any]] = []

    for idx, entry in enumerate(apis):
        url = entry.get("apiURL", "")
        auth_type = str(entry.get("authType", "")).lower()
        
        logger.info("fetching_spec", extra={
            "correlation_id": correlation_id,
            "index": idx,
            "url": url,
            "auth_type": auth_type,
        })
        
        try:
            # Always send all available credentials - let Boomi/API decide what to use
            has_api_key = "x-api-key" in entry
            has_oauth = all(key in entry for key in ["clientId", "clientSecret"])
            token_url = entry.get("tokenUrl") or args.oauth_token_url
            
            if has_api_key and has_oauth and token_url:
                # Send both API key and OAuth token - let the gateway decide
                logger.debug("sending_all_credentials", extra={
                    "correlation_id": correlation_id,
                    "index": idx,
                    "url": url,
                    "has_api_key": True,
                    "has_oauth": True,
                    "declared_auth_type": auth_type
                })
                status, headers, body = fetch_with_combined(
                    url,
                    entry["x-api-key"],
                    entry["clientId"],
                    entry["clientSecret"],
                    entry.get("scope", ""),
                    token_url,
                    correlation_id,
                )
            elif has_api_key and not has_oauth:
                # Only API key available
                logger.debug("sending_api_key_only", extra={
                    "correlation_id": correlation_id,
                    "index": idx,
                    "url": url,
                    "declared_auth_type": auth_type
                })
                status, headers, body = fetch_with_apikey(
                    url, entry["x-api-key"], correlation_id
                )
            elif has_oauth and not has_api_key:
                # Only OAuth available
                if not token_url:
                    logger.error("oauth_token_url_missing", extra={
                        "correlation_id": correlation_id,
                        "index": idx,
                        "url": url,
                    })
                    failures += 1
                    continue
                logger.debug("sending_oauth_only", extra={
                    "correlation_id": correlation_id,
                    "index": idx,
                    "url": url,
                    "declared_auth_type": auth_type
                })
                status, headers, body = fetch_with_oauth(
                    url,
                    entry["clientId"],
                    entry["clientSecret"],
                    entry.get("scope", ""),
                    token_url,
                    correlation_id,
                )
            else:
                # No credentials available - try without authentication
                logger.warning("no_credentials_available", extra={
                    "correlation_id": correlation_id,
                    "index": idx,
                    "url": url,
                    "declared_auth_type": auth_type,
                })
                # Try without authentication (some APIs might be public)
                try:
                    request = urllib_request.Request(url, headers={
                        "Accept": "application/json",
                        "User-Agent": "APIsec-Python-Scripts/1.0"
                    })
                    with urllib_request.urlopen(request, timeout=30) as response:
                        response_headers = dict(response.headers)
                        body = response.read().decode()
                    status, headers, body = 200, response_headers, body
                except HTTPError as e:
                    status, headers, body = e.code, dict(e.headers), e.read().decode()
                except Exception as e:
                    status, headers, body = 500, {}, str(e)

            if status != 200:
                waf_blocked = status == 500 and "Web Page Blocked" in body
                logger.warning("http_error", extra={
                    "correlation_id": correlation_id,
                    "index": idx,
                    "url": url,
                    "status_code": status,
                    "waf_blocked": waf_blocked,
                })
                failures += 1
                continue

            ok, reason = is_openapi_json(status, headers, body)
            if not ok:
                logger.warning("not_openapi_json", extra={
                    "correlation_id": correlation_id,
                    "index": idx,
                    "url": url,
                    "reason": reason,
                })
                failures += 1
                continue

            # Save spec to output directory
            name = (
                url.split("/")[-2]
                if url.endswith("/openapi.json")
                else url.split("/")[-1].replace(".json", "")
            )
            spec_file = out_dir / f"{name}_spec.json"
            
            # Parse and re-serialize for consistent formatting
            spec_data = json.loads(body)
            spec_file.write_text(json.dumps(spec_data, indent=2, ensure_ascii=False))
            
            logger.info("spec_saved", extra={
                "correlation_id": correlation_id,
                "index": idx,
                "url": url,
                "output_file": str(spec_file),
                "file_size_bytes": spec_file.stat().st_size,
            })
            
            # Track successful fetch
            fetched_specs.append({
                "index": idx,
                "url": url,
                "auth_type": auth_type,
                "output_file": str(spec_file),
                "name": name,
            })
            successes += 1
        except Exception as e:  # noqa: BLE001
            log_script_error(SCRIPT_NAME, correlation_id, e, exc_info=True)
            logger.error("spec_fetch_failed", extra={
                "correlation_id": correlation_id,
                "index": idx,
                "url": url,
            })
            failures += 1

    # Create receipt
    receipt = {
        "config_file": args.config,
        "total_entries": len(apis),
        "successes": successes,
        "failures": failures,
        "fetched_specs": fetched_specs,
        "output_directory": str(out_dir),
    }
    
    # Write receipt to output directory
    receipt_path = write_receipt(out_dir, SCRIPT_NAME, receipt)
    
    logger.info("receipt_created", extra={
        "correlation_id": correlation_id,
        "receipt_path": str(receipt_path),
        "successes": successes,
        "failures": failures,
    })
    
    # Log completion
    log_script_complete(SCRIPT_NAME, correlation_id, receipt)
    
    # Output result as JSON envelope
    ok_json(SCRIPT_NAME, {
        "successes": successes,
        "failures": failures,
        "total": len(apis),
        "fetched_specs": fetched_specs,
        "output_directory": str(out_dir),
        "receipt_file": str(receipt_path),
    })


if __name__ == "__main__":  # pragma: no cover
    main()

