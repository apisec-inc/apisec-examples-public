#!/usr/bin/env python3
"""Common helpers for standalone examples (no external deps).

Why: Provide consistent env handling, curl invocation, output schema, and
basic filesystem guardrails across all example scripts.
"""

from __future__ import annotations

import json
import logging
import os
import subprocess
import sys
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from shutil import which
from typing import Any, NoReturn, cast

# Get logger for this module
logger = logging.getLogger(__name__)

DEFAULT_OUTPUT_DIR = "output"
EXAMPLES_ROOT_SENTINEL = "examples/python-scripts"


@dataclass(frozen=True)
class EnvConfig:
    apisec_host: str
    apisec_api_url: str
    apisec_api_token: str
    apisec_output_dir: str


def utc_now_iso() -> str:
    return datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def new_request_id() -> str:
    return str(uuid.uuid4())


def get_env(key: str, default: str | None = None, required: bool = False) -> str:
    value = os.getenv(key, default if default is not None else "")
    if required and not value:
        err_print(f"Required environment variable '{key}' is not set")
        sys.exit(2)
    return value


def normalize_token(raw: str) -> str:
    token = raw.strip()
    if not token:
        return token
    if token.lower().startswith("bearer "):
        return token
    # Accept raw tokens and add Bearer prefix automatically
    return f"Bearer {token}"


def load_config() -> EnvConfig:
    host = get_env("APISEC_HOST", "https://api.apisecapps.com")
    api_url = get_env("APISEC_API_URL", "https://api.apisecapps.com/v1")
    token_raw = get_env("APISEC_API_TOKEN", required=True)
    token = normalize_token(token_raw)
    output_dir = get_env("APISEC_OUTPUT_DIR", DEFAULT_OUTPUT_DIR)
    return EnvConfig(
        apisec_host=host,
        apisec_api_url=api_url.rstrip("/"),
        apisec_api_token=token,
        apisec_output_dir=output_dir,
    )


def ensure_output_dir(path: str, force: bool = False) -> Path:
    p = Path(path or DEFAULT_OUTPUT_DIR)
    p.mkdir(parents=True, exist_ok=True)
    
    logger.debug("output_directory_created", extra={
        "path": str(p),
        "force": force
    })
    
    # Guardrail: ensure within repo root (examples/python-scripts) unless forced
    if not force:
        try:
            resolved = p.resolve()
            repo_root = Path(__file__).resolve().parents[1]
            if os.getenv("APISEC_DEBUG") == "1":  # pragma: no cover
                logger.debug("output_directory_check", extra={
                    "resolved": str(resolved),
                    "repo_root": str(repo_root)
                })
            # Proper containment check instead of fragile substring matching
            try:
                resolved.relative_to(repo_root)
                logger.debug("output_directory_validated", extra={
                    "path": str(resolved),
                    "within_repo": True
                })
            except ValueError:
                logger.error("output_directory_validation_failed", extra={
                    "path": str(resolved),
                    "repo_root": str(repo_root),
                    "reason": "path outside repo"
                })
                err_print("Refusing to write outside examples/python-scripts without --force")
                sys.exit(2)
        except Exception as e:
            # If resolution fails, be conservative
            logger.error("output_directory_resolution_failed", extra={
                "path": path,
                "error": str(e)
            })
            err_print("Unable to resolve output path; pass --force to override")
            sys.exit(2)
    return p


def run_curl(args: list[str]) -> tuple[int, str, str]:
    """Run a curl command, returning (exit_code, stdout, stderr)."""
    _validate_curl_args(args)
    curl_path = which("curl")
    if not curl_path:
        logger.error("curl_not_found", extra={"path_checked": "PATH"})
        raise ValueError("'curl' executable not found in PATH")
    
    cmd = [curl_path, *args]
    logger.debug("curl_command_executing", extra={
        "curl_path": curl_path,
        "arg_count": len(args)
    })
    
    proc = subprocess.run(  # noqa: S603 - args validated; shell=False; binary resolved via PATH
        cmd,
        capture_output=True,
        text=True,
        check=False,
    )
    
    logger.debug("curl_command_completed", extra={
        "return_code": proc.returncode,
        "stdout_length": len(proc.stdout),
        "stderr_length": len(proc.stderr)
    })
    
    return proc.returncode, proc.stdout, proc.stderr


def ok_json(script: str, data: dict[str, Any]) -> None:
    payload = {
        "script": script,
        "version": "v1",
        "timestamp": utc_now_iso(),
        "request_id": new_request_id(),
        "status": "success",
        "data": data,
    }
    print(json.dumps(payload, ensure_ascii=False))


def err_json(
    script: str,
    code: str,
    message: str,
    why: str,
    suggestion: str,
    exit_code: int = 1,
) -> NoReturn:
    payload = {
        "script": script,
        "version": "v1",
        "timestamp": utc_now_iso(),
        "request_id": new_request_id(),
        "status": "error",
        "error": {
            "code": code,
            "message": message,
            "why": why,
            "suggestion": suggestion,
        },
    }
    print(json.dumps(payload, ensure_ascii=False))
    sys.exit(exit_code)


def err_print(msg: str) -> None:
    print(msg, file=sys.stderr)


def write_receipt(output_dir: Path, script_name: str, data: dict[str, Any]) -> Path:
    ts = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    filename = f"{script_name}-{ts}.json"
    dest = output_dir / filename
    
    logger.debug("receipt_writing", extra={
        "script": script_name,
        "output_dir": str(output_dir),
        "receipt_file": filename
    })
    
    dest.write_text(json.dumps(data, ensure_ascii=False, indent=2))
    
    logger.info("receipt_written", extra={
        "script": script_name,
        "path": str(dest),
        "bytes": dest.stat().st_size
    })
    
    return dest


def curl_json_or_exit(script: str, curl_args: list[str], verbose: bool = False) -> dict[str, Any]:
    try:
        rc, out, err = run_curl(curl_args)
    except ValueError as ex:
        err_json(
            script,
            code="invalid_input",
            message="Refusing to execute unsafe curl arguments",
            why=str(ex),
            suggestion="Allow only http(s) URLs and safe flags; remove disallowed flags or CRLF.",
            exit_code=2,
        )
    if verbose and err:
        err_print(err.strip())
    if rc != 0:
        err_json(
            script,
            code="curl_failed",
            message="HTTP request failed",
            why=err.strip() or "curl returned non-zero",
            suggestion="Verify APISEC_API_URL, network connectivity, and token",
            exit_code=3,
        )
    try:
        loaded = json.loads(out or "{}")
        if isinstance(loaded, dict):
            return cast("dict[str, Any]", loaded)
        # Normalize non-dict responses
        return {"raw": loaded}
    except json.JSONDecodeError:
        err_json(
            script,
            code="invalid_json",
            message="Server returned non-JSON response",
            why=(out[:200] if out else "empty response"),
            suggestion="Retry with --verbose and inspect stderr",
            exit_code=4,
        )
    raise SystemExit(4)


def auth_header(token: str) -> str:
    # Return a single Authorization header string
    return f"Authorization: {token}"


def _validate_curl_args(args: list[str]) -> None:
    """Validate curl args to mitigate untrusted input risks.

    Rules (MVP):
    - Disallow output-to-file and external config flags (e.g., -o/--output, -K/--config)
    - Disallow protocol schemes other than http/https for URL-like args
    - Disallow CR/LF characters in header values to prevent header injection
    """
    logger.debug("curl_args_validation_started", extra={"arg_count": len(args)})
    
    disallowed_flags = {
        "-K",
        "--config",
        "-o",
        "--output",
        "-O",
        "--remote-name",
        "--dump-config",
        "--libcurl",
    }

    # Identify whether the previous token was a header specifier
    prev_was_header = False
    prev_was_data = False  # -d/--data/--data-raw/--data-binary
    prev_was_form = False  # -F/--form
    i = 0
    while i < len(args):
        a = args[i]
        # Remember if the CURRENT token is a header value (i.e. previous token was -H)
        is_header_value = prev_was_header

        # Flag checks
        if a in disallowed_flags:
            logger.warning("curl_validation_disallowed_flag", extra={
                "flag": a,
                "reason": "security"
            })
            raise ValueError(f"Disallowed curl flag: {a}")

        # Header value checks: next token after -H/--header must not contain CR/LF
        if prev_was_header:
            if "\n" in a or "\r" in a:
                logger.warning("curl_validation_header_injection", extra={
                    "reason": "newline in header value"
                })
                raise ValueError("Header value contains newline characters (CR/LF) which is unsafe")
            prev_was_header = False

        if a in ("-H", "--header"):
            prev_was_header = True

        # Track data/form flags so we don't mis-parse JSON or form field values as URLs
        if a in ("-d", "--data", "--data-raw", "--data-binary"):
            prev_was_data = True
        elif a in ("-F", "--form"):
            prev_was_form = True
        else:
            # Only enforce URL scheme checks on standalone URL tokens (not JSON or key=value)
            if not (prev_was_data or prev_was_form or is_header_value):
                if a.startswith("http://") or a.startswith("https://"):
                    pass  # allowed
                # Tokens that contain URLs inside JSON or as key=value pairs should not be
                # treated as standalone URLs. Skip tokens that start with '{' or '['
                # (likely JSON), or tokens that contain '=' (form fields).
                elif a.startswith("{") or a.startswith("[") or ("=" in a):
                    pass
                elif "://" in a:
                    lower = a.lower()
                    if not (lower.startswith("http://") or lower.startswith("https://")):
                        logger.warning("curl_validation_unsupported_scheme", extra={
                            "scheme": a.split("://")[0] if "://" in a else "unknown"
                        })
                        raise ValueError(f"Unsupported URL scheme in argument: {a}")

        # Reset one-shot flags when their value token has been consumed
        if prev_was_data:
            prev_was_data = False
        if prev_was_form:
            prev_was_form = False

        i += 1

    # If we ended with -H and no value, it's malformed
    if prev_was_header:
        logger.warning("curl_validation_malformed", extra={"reason": "header flag without value"})
        raise ValueError("-H/--header provided without a value")
    
    logger.debug("curl_args_validation_passed", extra={"arg_count": len(args)})
