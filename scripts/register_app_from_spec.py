#!/usr/bin/env python3
"""Register an application from an OpenAPI spec (file or URL) and create instances.

2-3 API calls: /applications/oas → /instances/batch → (optional) /applications/{id}

Usage:
  uv run python ./scripts/register_app_from_spec.py \
    --app-name "TEST-reg-app-fr-spec" --spec-file openapi.json --verbose

Environment:
  APISEC_API_TOKEN ("Bearer " is not required)
  APISEC_OUTPUT_DIR (prefer to kepp default "output/")
"""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path
from typing import Any

LIB_DIR = Path(__file__).resolve().parents[1] / "lib"
if str(LIB_DIR) not in sys.path:
    sys.path.insert(0, str(LIB_DIR))
# Also allow importing sibling scripts as modules (e.g., fetch_spec)
SCRIPTS_DIR = Path(__file__).resolve().parent
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))
from centralize_logging import get_logger, new_correlation_id, setup_logging
from common import (
    EnvConfig,
    auth_header,
    curl_json_or_exit,
    ensure_output_dir,
    err_json,
    load_config,
    ok_json,
    write_receipt,
)

SCRIPT = "register_app_from_spec"
logger = get_logger(__name__)


def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description=SCRIPT)
    g = p.add_mutually_exclusive_group(required=True)
    g.add_argument("--spec-file", help="Path to OpenAPI file (json/yaml)")
    g.add_argument("--spec-url", help="URL to OpenAPI spec")
    p.add_argument(
        "--auth-from",
        dest="auth_from",
        help=("Path to auth JSON for protected URL (default: config/auth.json if present)"),
    )
    p.add_argument("--app-name", required=True, help="Application name")
    p.add_argument("--output-dir", default="", help="Output directory (default: output/)")
    p.add_argument("--format", choices=["json", "table"], default="json")
    p.add_argument("--dry-run", action="store_true")
    p.add_argument("--verbose", action="store_true")
    p.add_argument("--force", action="store_true", help="Bypass output path guard")
    return p.parse_args()


def main() -> None:
    setup_logging()
    correlation_id = new_correlation_id()
    
    args = parse_args()
    cfg: EnvConfig = load_config()
    
    logger.info("register_app_from_spec_started", extra={
        "correlation_id": correlation_id,
        "app_name": args.app_name,
        "has_spec_file": args.spec_file is not None,
        "has_spec_url": args.spec_url is not None,
        "has_auth": args.auth_from is not None,
    })

    # Local minimal JSON dump to avoid extra imports
    def json_dumps(x: Any) -> str:
        import json as _json

        return _json.dumps(x, ensure_ascii=False)

    out_dir = ensure_output_dir(args.output_dir or cfg.apisec_output_dir, force=args.force)

    if args.dry_run:
        logger.info("dry_run_mode", extra={
            "correlation_id": correlation_id,
            "app_name": args.app_name,
        })
        ok_json(SCRIPT, {"dry_run": True, "app_name": args.app_name})
        return

    # Build curl args for POST /applications/oas (multipart)
    url = f"{cfg.apisec_api_url}/applications/oas"
    origin_value = os.getenv("APISEC_TENANT", "TENANT_PORTAL")
    curl_args = [
        "-sS",
        "-X",
        "POST",
        url,
        "-H",
        auth_header(cfg.apisec_api_token),
    ]
    if args.verbose:
        curl_args.insert(1, "-v")

    if args.spec_file:
        spec_path = Path(args.spec_file)
        if not spec_path.exists():
            logger.error("spec_file_not_found", extra={
                "correlation_id": correlation_id,
                "spec_file": str(spec_path),
            })
            err_json(
                SCRIPT,
                code="spec_not_found",
                message=f"Spec file not found: {spec_path}",
                why="Path does not exist",
                suggestion="Provide a valid --spec-file path",
                exit_code=2,
            )
        logger.info("using_spec_file", extra={
            "correlation_id": correlation_id,
            "spec_file": str(spec_path),
            "app_name": args.app_name,
        })
        curl_args += [
            "-F",
            f"fileUpload=@{spec_path};type=application/json",
            "-F",
            f"applicationName={args.app_name}",
            "-F",
            f"origin={origin_value}",
            "-F",
            "oasUrl=",
        ]
    # Handle spec URL (with or without auth)
    elif args.spec_url:
        # Only use auth if explicitly provided via --auth-from
        chosen_auth = args.auth_from
        if not chosen_auth:
            # Public URL: send empty file with filename like UI does
            logger.info("using_public_spec_url", extra={
                "correlation_id": correlation_id,
                "spec_url": args.spec_url,
                "app_name": args.app_name,
            })
            import tempfile
            
            # Create empty file (like UI sends empty.txt)
            with tempfile.NamedTemporaryFile(mode='w', suffix='.txt', delete=False) as tmp:
                tmp_path = Path(tmp.name)
                # Write nothing - empty file
            
            curl_args += [
                "-F",
                f"fileUpload=@{tmp_path};type=text/plain",
                "-F",
                f"applicationName={args.app_name}",
                "-F",
                f"origin={origin_value}",
                "-F",
                f"oasUrl={args.spec_url}",
            ]
        else:
            # Lazy import to avoid extra deps; reuse fetch_spec via subprocess for simplicity
            logger.info("fetching_protected_spec", extra={
                "correlation_id": correlation_id,
                "spec_url": args.spec_url,
                "auth_from": chosen_auth,
            })
            
            import contextlib
            import json as _json

            # Simulate CLI call by constructing a small shim
            import tempfile
            from io import StringIO

            from fetch_spec import main as fetch_main

            # Capture stdout JSON from fetch_spec (download into repo output dir)
            with tempfile.TemporaryDirectory(dir=str(out_dir)) as tmpdir:
                tmp_out = Path(tmpdir)
                # Monkey-patch sys.argv for fetch_spec
                saved_argv = sys.argv
                try:
                    sys.argv = [
                        "fetch_spec.py",
                        "--url",
                        args.spec_url,
                        "--auth-from",
                        chosen_auth,
                        "--output-dir",
                        str(tmp_out),
                    ]
                    with contextlib.redirect_stdout(StringIO()) as buf:
                        fetch_main()
                    payload = _json.loads(buf.getvalue() or "{}")
                    spec_path = Path(str(payload.get("data", {}).get("file", "")))
                    if not spec_path.exists():
                        logger.error("protected_spec_fetch_failed", extra={
                            "correlation_id": correlation_id,
                            "spec_url": args.spec_url,
                        })
                        err_json(
                            SCRIPT,
                            code="fetch_failed",
                            message="Protected spec fetch did not produce a file",
                            why="Missing file path in fetch_spec response",
                            suggestion="Run fetch_spec.py separately to diagnose",
                            exit_code=3,
                        )
                    logger.info("protected_spec_fetched", extra={
                        "correlation_id": correlation_id,
                        "spec_path": str(spec_path),
                    })
                finally:
                    sys.argv = saved_argv
                # Convert to file upload flow
                curl_args += [
                    "-F",
                    f"fileUpload=@{spec_path};type=application/json",
                    "-F",
                    f"applicationName={args.app_name}",
                    "-F",
                    f"origin={origin_value}",
                    "-F",
                    "oasUrl=",
                ]

    logger.info("registering_application", extra={
        "correlation_id": correlation_id,
        "app_name": args.app_name,
    })
    
    reg = curl_json_or_exit(SCRIPT, curl_args, verbose=args.verbose)

    app_id = reg.get("applicationId") or reg.get("application_id")
    host_urls = reg.get("hostUrls") or []

    if not app_id:
        import json as _json
        logger.error("application_creation_failed", extra={
            "correlation_id": correlation_id,
            "app_name": args.app_name,
            "response_keys": list(reg.keys()) if isinstance(reg, dict) else [],
        })
        err_json(
            SCRIPT,
            code="create_failed",
            message="Application was not created (no applicationId in response)",
            why=_json.dumps(reg, ensure_ascii=False)[:800],
            suggestion=(
                "Verify oasUrl is reachable and valid, or try --spec-file. "
                "If using protected URL, supply --auth-from pointing to a valid auth JSON."
            ),
            exit_code=3,
        )
    
    logger.info("application_registered", extra={
        "correlation_id": correlation_id,
        "app_id": app_id,
        "app_name": args.app_name,
        "host_urls": host_urls if isinstance(host_urls, list) else [host_urls],
    })

    created_instances: list[str] = []
    if app_id and host_urls:
        logger.info("creating_instances", extra={
            "correlation_id": correlation_id,
            "app_id": app_id,
            "host_url_count": len(host_urls) if isinstance(host_urls, list) else 1,
        })
        
        batch_url = f"{cfg.apisec_api_url}/applications/{app_id}/instances/batch"
        host_list = host_urls if isinstance(host_urls, list) else [host_urls]
        payload = {"instanceRequestItems": [{"hostUrl": h} for h in host_list]}
        curl_args2 = [
            "-sS",
            "-X",
            "POST",
            batch_url,
            "-H",
            auth_header(cfg.apisec_api_token),
            "-H",
            "Content-Type: application/json",
            "-d",
            json_dumps(payload),
        ]

        batch = curl_json_or_exit(SCRIPT, curl_args2, verbose=args.verbose)
        # Primary: take IDs from batch response if provided
        created_instances = [
            i.get("instanceId", "") for i in batch.get("instances", []) if isinstance(i, dict)
        ]

        # Fallback: query app details and match by hostUrl to capture instance IDs
        if not created_instances:
            details_url = f"{cfg.apisec_api_url}/applications/{app_id}"
            curl_args3 = [
                "-sS", "-X", "GET", details_url,
                "-H", auth_header(cfg.apisec_api_token),
            ]
            details = curl_json_or_exit(SCRIPT, curl_args3, verbose=args.verbose)
            instances = details.get("instances", []) if isinstance(details, dict) else []
            host_set = set(host_list)
            created_instances = [
                inst.get("instanceId", "")
                for inst in instances
                if isinstance(inst, dict) and inst.get("hostUrl") in host_set
            ]

        logger.info("instances_created", extra={
            "correlation_id": correlation_id,
            "app_id": app_id,
            "instance_ids": created_instances,
        })

    receipt = {
        "applicationId": app_id,
        "applicationName": args.app_name,
        "createdInstanceIds": created_instances,
    }
    write_receipt(out_dir, SCRIPT, receipt)
    
    logger.info("register_app_from_spec_completed", extra={
        "correlation_id": correlation_id,
        "app_id": app_id,
        "instance_count": len(created_instances),
    })
    
    ok_json(SCRIPT, receipt)


if __name__ == "__main__":
    main()
