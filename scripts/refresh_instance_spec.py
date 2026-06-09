#!/usr/bin/env python3
"""Refresh application OpenAPI spec from file or URL.

Note: Refresh is performed at application level (affects instances).
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

LIB_DIR = Path(__file__).resolve().parents[1] / "lib"
if str(LIB_DIR) not in sys.path:
    sys.path.insert(0, str(LIB_DIR))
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

SCRIPT = "refresh_instance_spec"
logger = get_logger(__name__)


def create_instance(cfg: EnvConfig, app_id: str, host_url: str, verbose: bool = False) -> dict[str, Any]:
    """Create a new instance for the application."""
    batch_url = f"{cfg.apisec_api_url}/applications/{app_id}/instances/batch"
    payload = {"instanceRequestItems": [{"hostUrl": host_url}]}
    
    curl_args = [
        "-sS", "-X", "POST", batch_url,
        "-H", auth_header(cfg.apisec_api_token),
        "-H", "Content-Type: application/json",
        "-d", json.dumps(payload),
    ]
    
    if verbose:
        curl_args.insert(1, "-v")
    
    return curl_json_or_exit(SCRIPT, curl_args, verbose=verbose)


def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description=SCRIPT)
    p.add_argument("--app-id", required=True, help="Application ID")
    p.add_argument("--instance-id", help="Instance ID (optional - will create if not provided)")
    g = p.add_mutually_exclusive_group(required=True)
    g.add_argument("--spec-file")
    g.add_argument("--spec-url")
    p.add_argument(
        "--auth-from",
        dest="auth_from",
        help="Path to auth JSON config to fetch protected spec URL",
    )
    p.add_argument("--output-dir", default="")
    p.add_argument("--dry-run", action="store_true")
    p.add_argument("--verbose", action="store_true")
    p.add_argument("--force", action="store_true")
    return p.parse_args()


def main() -> None:
    setup_logging()
    correlation_id = new_correlation_id()
    
    args = parse_args()
    cfg: EnvConfig = load_config()
    
    logger.info("refresh_instance_spec_started", extra={
        "correlation_id": correlation_id,
        "app_id": args.app_id,
        "instance_id": args.instance_id,
        "has_spec_file": args.spec_file is not None,
        "has_spec_url": args.spec_url is not None,
    })
    
    out_dir = ensure_output_dir(args.output_dir or cfg.apisec_output_dir, force=args.force)

    if args.dry_run:
        logger.info("dry_run_mode", extra={
            "correlation_id": correlation_id,
            "app_id": args.app_id,
            "instance_id": args.instance_id,
        })
        ok_json(SCRIPT, {"dry_run": True, "app_id": args.app_id})
        return

    url = f"{cfg.apisec_api_url}/applications/{args.app_id}/oas"
    curl_args = [
        "-sS",
        "-X",
        "PUT",
        url,
        "-H",
        auth_header(cfg.apisec_api_token),
    ]

    if args.spec_file:
        pth = Path(args.spec_file)
        if not pth.exists():
            err_json(
                SCRIPT,
                code="spec_not_found",
                message=f"Spec file not found: {pth}",
                why="Path does not exist",
                suggestion="Provide a valid --spec-file path",
                exit_code=2,
            )
        curl_args += [
            "-F",
            f"fileUpload=@{pth};type=application/json",
            "-F",
            "origin=TENANT_PORTAL",
            "-F",
            "oasUrl=",
        ]
    elif args.auth_from:
        import contextlib
        import json as _json
        import tempfile
        from io import StringIO

        from fetch_spec import main as fetch_main

        with tempfile.TemporaryDirectory(dir=str(out_dir)) as tmpdir:
            tmp_out = Path(tmpdir)
            saved_argv = sys.argv
            try:
                sys.argv = [
                    "fetch_spec.py",
                    "--url",
                    args.spec_url,
                    "--auth-from",
                    args.auth_from,
                    "--output-dir",
                    str(tmp_out),
                ]
                with contextlib.redirect_stdout(StringIO()) as buf:
                    fetch_main()
                payload = _json.loads(buf.getvalue() or "{}")
                spec_path = Path(str(payload.get("data", {}).get("file", "")))
                if not spec_path.exists():
                    err_json(
                        SCRIPT,
                        code="fetch_failed",
                        message="Protected spec fetch did not produce a file",
                        why="Missing file path in fetch_spec response",
                        suggestion="Run fetch_spec.py separately to diagnose",
                        exit_code=3,
                    )
            finally:
                sys.argv = saved_argv
        curl_args += [
            "-F",
            f"fileUpload=@{spec_path};type=application/json",
            "-F",
            "origin=TENANT_PORTAL",
            "-F",
            "oasUrl=",
        ]
    else:
        curl_args += [
            "-F",
            "fileUpload=",
            "-F",
            "origin=TENANT_PORTAL",
            "-F",
            f"oasUrl={args.spec_url}",
        ]

    try:
        logger.info("refreshing_spec", extra={
            "correlation_id": correlation_id,
            "app_id": args.app_id,
        })
        
        res = curl_json_or_exit(SCRIPT, curl_args, verbose=args.verbose)
        
        logger.info("spec_refreshed", extra={
            "correlation_id": correlation_id,
            "app_id": args.app_id,
        })
        
        receipt = {
            "applicationId": args.app_id, 
            "refreshed": True, 
            "response": res,
            "correlation_id": correlation_id,
        }
        
        # If instance-id was provided but refresh failed, try to create the instance
        if args.instance_id and not res.get("success", True):
            print(f"⚠️  Refresh failed for instance {args.instance_id}. Attempting to create instance...")
            
            # Extract host URL from spec if available
            host_url = None
            if args.spec_file:
                spec_path = Path(args.spec_file)
                if spec_path.exists():
                    try:
                        with spec_path.open("r") as f:
                            spec_data = json.load(f)
                            servers = spec_data.get("servers", [])
                            if servers and isinstance(servers[0], dict):
                                host_url = servers[0].get("url")
                    except Exception as e:
                        print(f"⚠️  Could not parse spec for host URL: {e}")
            
            if host_url:
                try:
                    instance_res = create_instance(cfg, args.app_id, host_url, args.verbose)
                    receipt["instance_created"] = True
                    receipt["instance_response"] = instance_res
                    print(f"✅ Created instance for {host_url}")
                except Exception as e:
                    print(f"❌ Failed to create instance: {e}")
                    receipt["instance_creation_failed"] = str(e)
            else:
                print("❌ Cannot create instance: No host URL found in spec")
                receipt["instance_creation_failed"] = "No host URL found in spec"
        
        write_receipt(out_dir, SCRIPT, receipt)
        ok_json(SCRIPT, {"applicationId": args.app_id, "refreshed": True})
        
    except Exception as e:
        logger.error("spec_refresh_failed", extra={
            "correlation_id": correlation_id,
            "app_id": args.app_id,
            "error": str(e),
        })
        
        # If refresh fails and we have an instance-id, try to create the instance
        if args.instance_id:
            print(f"⚠️  Refresh failed: {e}. Attempting to create instance...")
            
            # Extract host URL from spec if available
            host_url = None
            if args.spec_file:
                spec_path = Path(args.spec_file)
                if spec_path.exists():
                    try:
                        with spec_path.open("r") as f:
                            spec_data = json.load(f)
                            servers = spec_data.get("servers", [])
                            if servers and isinstance(servers[0], dict):
                                host_url = servers[0].get("url")
                    except Exception as parse_e:
                        print(f"⚠️  Could not parse spec for host URL: {parse_e}")
            
            if host_url:
                try:
                    instance_res = create_instance(cfg, args.app_id, host_url, args.verbose)
                    
                    logger.info("instance_created_after_refresh_failure", extra={
                        "correlation_id": correlation_id,
                        "app_id": args.app_id,
                        "host_url": host_url,
                    })
                    
                    receipt = {
                        "applicationId": args.app_id,
                        "instance_created": True,
                        "instance_response": instance_res,
                        "refresh_failed": str(e),
                        "correlation_id": correlation_id,
                    }
                    write_receipt(out_dir, SCRIPT, receipt)
                    ok_json(SCRIPT, {"applicationId": args.app_id, "instance_created": True})
                    return
                except Exception as create_e:
                    print(f"❌ Failed to create instance: {create_e}")
                    err_json(
                        SCRIPT,
                        code="both_failed",
                        message="Both refresh and instance creation failed",
                        why=f"Refresh: {e}, Create: {create_e}",
                        suggestion="Check app-id and spec file validity",
                        exit_code=3,
                    )
            else:
                err_json(
                    SCRIPT,
                    code="refresh_failed_no_host",
                    message="Refresh failed and cannot create instance",
                    why=f"Refresh failed: {e}, No host URL found in spec",
                    suggestion="Check app-id and spec file validity",
                    exit_code=3,
                )
        else:
            # No instance-id provided, just fail
            err_json(
                SCRIPT,
                code="refresh_failed",
                message="Spec refresh failed",
                why=str(e),
                suggestion="Check app-id and spec file validity",
                exit_code=3,
            )


if __name__ == "__main__":
    main()
