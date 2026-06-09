#!/usr/bin/env python3
"""Fetch an OpenAPI spec from a protected URL using reusable auth providers.

Outputs a standard JSON envelope on stdout and writes the fetched spec to the
guarded output directory (default: examples/python-scripts/output/).

Usage (examples):
  uv run python examples/python-scripts/scripts/fetch_spec.py \
    --url "https://example.com/openapi.json" \
    --auth-from auth.json \
    --output-dir output
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path
from typing import Any

# Add examples lib to path for standalone execution
LIB_DIR = Path(__file__).resolve().parents[1] / "lib"
if str(LIB_DIR) not in sys.path:
    sys.path.insert(0, str(LIB_DIR))
from auth_providers import load_auth_provider
from centralize_logging import get_logger, new_correlation_id, setup_logging
from common import (
    ensure_output_dir,
    err_json,
    err_print,
    ok_json,
    run_curl,
    write_receipt,
)

logger = get_logger(__name__)


def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description="Fetch protected OpenAPI spec using auth providers")
    p.add_argument("--url", required=True, help="Spec URL (http/https)")
    p.add_argument(
        "--auth-from",
        dest="auth_from",
        help="Path to auth JSON config (see docs for schema)",
    )
    p.add_argument("--output-dir", default="output", help="Output directory (guarded)")
    p.add_argument(
        "--filename",
        default=None,
        help="Optional filename to write (defaults derived from URL)",
    )
    p.add_argument("--timeout-sec", type=float, default=60.0, help="HTTP timeout seconds")
    p.add_argument("--verbose", action="store_true", help="Print stderr from curl")
    p.add_argument("--force", action="store_true", help="Bypass output directory guard")
    return p.parse_args()


def load_auth_config(path: str | None) -> dict[str, Any] | None:
    if not path:
        return None
    cfg_path = Path(path)
    if not cfg_path.exists():
        err_print(f"Auth config not found: {cfg_path}")
        sys.exit(2)
    try:
        loaded = json.loads(cfg_path.read_text())
        return loaded if isinstance(loaded, dict) else None
    except Exception as ex:
        err_print(f"Failed to read auth config: {ex}")
        sys.exit(2)


def main() -> None:
    setup_logging()
    correlation_id = new_correlation_id()
    
    ns = parse_args()

    logger.info("fetch_spec_started", extra={
        "correlation_id": correlation_id,
        "url": ns.url,
        "timeout_sec": ns.timeout_sec,
        "has_auth": ns.auth_from is not None,
    })

    # Prepare output dir (guarded)
    out_dir = ensure_output_dir(ns.output_dir, force=ns.force)
    
    logger.debug("output_dir_prepared", extra={
        "correlation_id": correlation_id,
        "output_dir": str(out_dir),
        "force": ns.force,
    })

    # Build curl args
    headers: list[str] = []
    # Determine auth config: ENV inline JSON, CLI flag, or default examples path
    inline_auth = os.getenv("AUTH_JSON")
    default_auth = Path(__file__).resolve().parents[1] / "config" / "auth.json"
    chosen_auth_path: str | None = ns.auth_from
    if inline_auth:
        # Inline ENV auth takes precedence
        try:
            auth_cfg = json.loads(inline_auth)
            if not isinstance(auth_cfg, dict):
                raise ValueError("AUTH_JSON must be a JSON object")
            logger.info("using_inline_auth_config", extra={
                "correlation_id": correlation_id,
                "has_auth": True
            })
        except Exception as ex:
            logger.error("inline_auth_parse_failed", extra={
                "correlation_id": correlation_id,
                "error_type": type(ex).__name__,
                "error_message": str(ex),
            }, exc_info=True)
            err_json(
                "fetch_spec",
                code="auth_config_error",
                message="Failed to parse inline AUTH_JSON",
                why=str(ex),
                suggestion="Ensure AUTH_JSON contains a valid JSON object per auth_providers schema",
                exit_code=2,
            )
    else:
        if not chosen_auth_path and default_auth.exists():
            chosen_auth_path = str(default_auth)
            logger.debug("using_default_auth_config", extra={
                "correlation_id": correlation_id,
                "auth_path": str(default_auth),
            })
        auth_cfg = load_auth_config(chosen_auth_path)

    if auth_cfg:
        try:
            provider = load_auth_provider(auth_cfg)
            req_args = provider.build_request_args()
            logger.info("auth_provider_loaded", extra={
                "correlation_id": correlation_id,
                "auth_type": auth_cfg.get("type", "unknown"),
            })
        except Exception as ex:
            logger.error("auth_provider_failed", extra={
                "correlation_id": correlation_id,
                "error_type": type(ex).__name__,
                "error_message": str(ex),
            }, exc_info=True)
            err_json(
                "fetch_spec",
                code="auth_config_error",
                message="Failed to initialize auth provider",
                why=str(ex),
                suggestion="Validate your auth.json matches the documented schema",
                exit_code=2,
            )
        # headers from provider if any
        for k, v in req_args.get("headers", {}).items():
            headers.extend(["-H", f"{k}: {v}"])

    # Timeout and URL
    curl_args = ["-sS", "--max-time", str(int(ns.timeout_sec)), *headers, ns.url]
    
    logger.debug("curl_request_starting", extra={
        "correlation_id": correlation_id,
        "url": ns.url,
        "timeout_sec": ns.timeout_sec,
    })

    rc, out, err = run_curl(curl_args)
    if ns.verbose and err:
        err_print(err.strip())
    if rc != 0:
        logger.error("spec_download_failed", extra={
            "correlation_id": correlation_id,
            "url": ns.url,
            "return_code": rc,
            "error_output": err.strip()[:500],
        })
        err_json(
            "fetch_spec",
            code="download_failed",
            message="Failed to download spec",
            why=err.strip() or "curl returned non-zero",
            suggestion="Check URL, auth config, and network connectivity",
            exit_code=3,
        )

    logger.info("spec_downloaded", extra={
        "correlation_id": correlation_id,
        "url": ns.url,
        "bytes": len(out.encode("utf-8")),
    })

    # Decide filename
    filename = ns.filename or Path(ns.url.split("?")[0]).name or "openapi.json"
    dest = out_dir / filename
    try:
        dest.write_text(out)
        logger.info("spec_file_written", extra={
            "correlation_id": correlation_id,
            "file_path": str(dest.resolve()),
            "bytes": len(out.encode("utf-8")),
        })
    except Exception as ex:
        logger.error("spec_write_failed", extra={
            "correlation_id": correlation_id,
            "file_path": str(dest),
            "error_type": type(ex).__name__,
            "error_message": str(ex),
        }, exc_info=True)
        err_json(
            "fetch_spec",
            code="write_failed",
            message="Failed to write downloaded spec",
            why=str(ex),
            suggestion="Ensure output dir is writable or pass --force",
            exit_code=4,
        )

    # Write receipt for audit trail
    receipt = {
        "url": ns.url,
        "file_path": str(dest.resolve()),
        "bytes": len(out.encode("utf-8")),
        "auth_used": auth_cfg is not None,
        "auth_type": auth_cfg.get("type", "none") if auth_cfg else "none",
        "correlation_id": correlation_id,
    }
    write_receipt(out_dir, "fetch_spec", receipt)
    
    logger.info("fetch_spec_completed", extra={
        "correlation_id": correlation_id,
        "file_path": str(dest.resolve()),
    })
    ok_json("fetch_spec", {"file": str(dest.resolve()), "bytes": len(out.encode("utf-8"))})


if __name__ == "__main__":
    main()
