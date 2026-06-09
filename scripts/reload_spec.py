#!/usr/bin/env python3
"""Reload OpenAPI spec for a specific instance.

This script uses the instance-specific reload endpoint with configurable options:
- Remove Missing Endpoints (default: true)
- Retain Existing Endpoint Configurations (default: false) 
- Retain Existing Parameter Values (default: false)

Usage:
  uv run python ./scripts/reload_spec.py \
    --app-id "$APP_ID" --instance-id "$INSTANCE_ID" --spec-file openapi.json

Environment:
  APISEC_API_URL (default https://api.apisecapps.com/v1)
  APISEC_API_TOKEN ("Bearer " is NOT required)
  APISEC_OUTPUT_DIR (default "output/")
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

SCRIPT = "reload_spec"
logger = get_logger(__name__)


def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description=SCRIPT)
    p.add_argument("--app-id", required=True, help="Application ID")
    p.add_argument("--instance-id", required=True, help="Instance ID")
    
    # Spec source (mutually exclusive)
    spec_group = p.add_mutually_exclusive_group(required=True)
    spec_group.add_argument("--spec-file", help="Path to OpenAPI file (json/yaml)")
    spec_group.add_argument("--spec-url", help="URL to OpenAPI spec")
    
    # Reload spec options (matching the UI defaults)
    # Use BooleanOptionalAction to allow explicit --foo/--no-foo for all options
    bool_action = getattr(argparse, "BooleanOptionalAction", None)
    if bool_action is None:
        # Python <3.9 fallback not expected for this project; keep store_true defaults
        p.add_argument(
            "--remove-missing-endpoints",
            action="store_true",
            default=True,
            help="Remove endpoints that are missing from the new spec (default: true)",
        )
        p.add_argument(
            "--retain-endpoint-configs",
            action="store_true",
            default=False,
            help="Retain existing endpoint configurations (default: false)",
        )
        p.add_argument(
            "--retain-param-values",
            action="store_true",
            default=False,
            help="Retain existing parameter values (default: false)",
        )
    else:
        p.add_argument(
            "--remove-missing-endpoints",
            action=bool_action,  # true/false via --remove-missing-endpoints/--no-remove-missing-endpoints
            default=True,
            help="Remove endpoints that are missing from the new spec (default: true)",
        )
        p.add_argument(
            "--retain-endpoint-configs",
            action=bool_action,  # true/false via --retain-endpoint-configs/--no-retain-endpoint-configs
            default=False,
            help="Retain existing endpoint configurations (default: false)",
        )
        p.add_argument(
            "--retain-param-values",
            action=bool_action,  # true/false via --retain-param-values/--no-retain-param-values
            default=False,
            help="Retain existing parameter values (default: false)",
        )
    
    p.add_argument(
        "--auth-from",
        dest="auth_from",
        help="Path to auth JSON for protected URL",
    )
    p.add_argument("--output-dir", default="", help="Output directory (default: output/)")
    p.add_argument("--dry-run", action="store_true")
    p.add_argument("--verbose", action="store_true")
    p.add_argument("--force", action="store_true", help="Bypass output path guard")
    return p.parse_args()


def parse_openapi_spec(spec_path: Path) -> dict[str, Any]:
    """Parse OpenAPI spec and extract server URLs."""
    try:
        with spec_path.open("r", encoding="utf-8") as f:
            if spec_path.suffix.lower() in [".yaml", ".yml"]:
                import yaml
                spec = yaml.safe_load(f)
            else:
                spec = json.load(f)
        
        return {
            "spec": spec,
            "title": spec.get("info", {}).get("title", "Unknown API"),
            "version": spec.get("info", {}).get("version", "Unknown"),
        }
    except Exception as e:
        logger.error("spec_parse_failed", extra={
            "spec_path": str(spec_path),
            "error": str(e),
        })
        err_json(
            SCRIPT,
            code="spec_parse_failed",
            message=f"Failed to parse OpenAPI spec: {spec_path}",
            why=str(e),
            suggestion="Ensure the spec file is valid JSON or YAML",
            exit_code=2,
        )
        raise SystemExit(2) from None


def main() -> None:
    setup_logging()
    correlation_id = new_correlation_id()
    
    args = parse_args()
    cfg: EnvConfig = load_config()
    
    logger.info("reload_spec_started", extra={
        "correlation_id": correlation_id,
        "app_id": args.app_id,
        "instance_id": args.instance_id,
        "has_spec_file": args.spec_file is not None,
        "has_spec_url": args.spec_url is not None,
        "remove_missing": args.remove_missing_endpoints,
        "retain_configs": args.retain_endpoint_configs,
        "retain_params": args.retain_param_values,
    })
    
    out_dir = ensure_output_dir(args.output_dir or cfg.apisec_output_dir, force=args.force)
    
    if args.dry_run:
        logger.info("dry_run_mode", extra={
            "correlation_id": correlation_id,
            "app_id": args.app_id,
            "instance_id": args.instance_id,
        })
        ok_json(SCRIPT, {
            "dry_run": True, 
            "app_id": args.app_id,
            "instance_id": args.instance_id,
            "options": {
                "remove_missing_endpoints": args.remove_missing_endpoints,
                "retain_endpoint_configs": args.retain_endpoint_configs,
                "retain_param_values": args.retain_param_values,
            }
        })
        return
    
    # Use the correct instance-specific endpoint
    url = f"{cfg.apisec_api_url}/applications/{args.app_id}/instances/{args.instance_id}/reload-spec"
    
    # Build curl args for the instance-specific reload endpoint
    curl_args = [
        "-sS", "-X", "POST", url,
        "-H", auth_header(cfg.apisec_api_token),
    ]
    
    if args.verbose:
        curl_args.insert(1, "-v")
    
    # Handle spec file vs URL
    if args.spec_file:
        spec_path = Path(args.spec_file)
        if not spec_path.exists():
            err_json(
                SCRIPT,
                code="spec_not_found",
                message=f"Spec file not found: {spec_path}",
                why="Path does not exist",
                suggestion="Provide a valid --spec-file path",
                exit_code=2,
            )
        
        # For file upload, we need to use multipart form data
        curl_args += [
            "-F", f"fileUpload=@{spec_path};type=application/json",
            # API semantics:
            #   overwriteVal = not retain_param_values
            #   overwriteEndpointConfig = not retain_endpoint_configs
            #   deleteEndpoints = remove_missing_endpoints
            "-F", f"overwriteVal={str((not args.retain_param_values)).lower()}",
            "-F", f"overwriteEndpointConfig={str((not args.retain_endpoint_configs)).lower()}",
            "-F", f"deleteEndpoints={str(args.remove_missing_endpoints).lower()}",
        ]
        
        logger.info("using_spec_file", extra={
            "correlation_id": correlation_id,
            "spec_file": str(spec_path),
            "app_id": args.app_id,
            "instance_id": args.instance_id,
        })
        
    else:
        # For URL-based spec, use the oasUrl parameter
        curl_args += [
            "-F", f"oasUrl={args.spec_url}",
            "-F", f"overwriteVal={str((not args.retain_param_values)).lower()}",
            "-F", f"overwriteEndpointConfig={str((not args.retain_endpoint_configs)).lower()}",
            "-F", f"deleteEndpoints={str(args.remove_missing_endpoints).lower()}",
        ]
        
        logger.info("using_spec_url", extra={
            "correlation_id": correlation_id,
            "spec_url": args.spec_url,
            "app_id": args.app_id,
            "instance_id": args.instance_id,
        })
    
    # Execute the reload
    try:
        res = curl_json_or_exit(SCRIPT, curl_args, verbose=args.verbose)
        
        logger.info("spec_reloaded", extra={
            "correlation_id": correlation_id,
            "app_id": args.app_id,
            "instance_id": args.instance_id,
        })
        
        # Write receipt with all details
        receipt = {
            "applicationId": args.app_id,
            "instanceId": args.instance_id,
            "reloaded": True,
            "options": {
                "remove_missing_endpoints": args.remove_missing_endpoints,
                "retain_endpoint_configs": args.retain_endpoint_configs,
                "retain_param_values": args.retain_param_values,
            },
            "response": res,
        }
        write_receipt(out_dir, SCRIPT, receipt)
        
        ok_json(SCRIPT, {
            "applicationId": args.app_id,
            "instanceId": args.instance_id,
            "reloaded": True,
            "options": receipt["options"],
        })
        
    except Exception as e:
        logger.error("reload_spec_failed", extra={
            "correlation_id": correlation_id,
            "app_id": args.app_id,
            "instance_id": args.instance_id,
            "error": str(e),
        })
        err_json(
            SCRIPT,
            code="reload_failed",
            message="Spec reload failed",
            why=str(e),
            suggestion="Check app-id, instance-id, and spec validity",
            exit_code=3,
        )


if __name__ == "__main__":
    main()
