#!/usr/bin/env python3
"""Create instances for an existing application.

This script provides flexible instance creation:
- Add custom host URLs: --host-url (can be used multiple times)
- Load host URLs from spec file: --from-spec-file
- Load host URLs from spec URL: --from-spec-url
- Mix and match: load from spec + add custom URLs

Usage:
  # Create single instance
  uv run python ./scripts/create_instances.py \
    --app-id "${APISEC_APP_ID}" --host-url "${APISEC_DEMOSPEC_URL}"
  
  # Create multiple instances
  uv run python ./scripts/create_instances.py \
    --app-id "${APISEC_APP_ID}" \
    --host-url "${APISEC_DEMOSPEC_URL}" \
    --host-url "https://staging.example.com"
  
  # Load host URLs from spec file
  uv run python ./scripts/create_instances.py \
    --app-id "${APISEC_APP_ID}" --from-spec-file openapi.json
  
  # Load host URLs from spec URL
  uv run python ./scripts/create_instances.py \
    --app-id "${APISEC_APP_ID}" --from-spec-url "${APISEC_DEMOSPEC_URL}"
  
  # Mix: load from spec + add custom URLs
  uv run python ./scripts/create_instances.py \
    --app-id "${APISEC_APP_ID}" \
    --from-spec-file openapi.json \
    --host-url "https://custom.example.com"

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

SCRIPT = "create_instances"
logger = get_logger(__name__)


def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description=SCRIPT)
    p.add_argument("--app-id", required=True, help="Application ID")
    
    # Host URL sources (can be combined)
    p.add_argument("--host-url", action="append", help="Host URL to create instance for (can be used multiple times)")
    p.add_argument("--from-spec-file", help="Path to OpenAPI spec file to extract host URLs")
    p.add_argument("--from-spec-url", help="URL to OpenAPI spec to extract host URLs")
    
    p.add_argument("--output-dir", default="", help="Output directory (default: output/)")
    p.add_argument("--dry-run", action="store_true")
    p.add_argument("--verbose", action="store_true")
    p.add_argument("--force", action="store_true", help="Bypass output path guard")
    return p.parse_args()


def parse_openapi_spec(spec_path: Path) -> list[str]:
    """Parse OpenAPI spec and extract server URLs."""
    try:
        with spec_path.open("r", encoding="utf-8") as f:
            if spec_path.suffix.lower() in [".yaml", ".yml"]:
                import yaml
                spec = yaml.safe_load(f)
            else:
                spec = json.load(f)
        
        # Extract server URLs
        servers = spec.get("servers", [])
        host_urls = []
        for server in servers:
            if isinstance(server, dict) and "url" in server:
                host_urls.append(server["url"])
        
        return host_urls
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


def create_instances_batch(cfg: EnvConfig, app_id: str, host_urls: list[str], verbose: bool = False) -> dict[str, Any]:
    """Create multiple instances using the batch endpoint."""
    if not host_urls:
        return {"instances": [], "message": "No host URLs provided"}
    
    logger.info("creating_instances_batch", extra={
        "app_id": app_id,
        "host_url_count": len(host_urls),
        "host_urls": host_urls,
    })
    
    batch_url = f"{cfg.apisec_api_url}/applications/{app_id}/instances/batch"
    payload = {"instanceRequestItems": [{"hostUrl": url} for url in host_urls]}
    
    curl_args = [
        "-sS", "-X", "POST", batch_url,
        "-H", auth_header(cfg.apisec_api_token),
        "-H", "Content-Type: application/json",
        "-d", json.dumps(payload),
    ]
    
    if verbose:
        curl_args.insert(1, "-v")
    
    return curl_json_or_exit(SCRIPT, curl_args, verbose=verbose)


def main() -> None:
    setup_logging()
    correlation_id = new_correlation_id()
    
    args = parse_args()
    cfg: EnvConfig = load_config()
    
    logger.info("create_instances_started", extra={
        "correlation_id": correlation_id,
        "app_id": args.app_id,
        "host_urls": args.host_url or [],
        "has_from_spec_file": args.from_spec_file is not None,
        "has_from_spec_url": args.from_spec_url is not None,
    })
    
    out_dir = ensure_output_dir(args.output_dir or cfg.apisec_output_dir, force=args.force)
    
    # Collect all host URLs from various sources
    host_urls = []
    
    # Add custom host URLs
    if args.host_url:
        host_urls.extend(args.host_url)
        logger.info("added_custom_host_urls", extra={
            "correlation_id": correlation_id,
            "host_urls": args.host_url,
        })
    
    # Load host URLs from spec file
    if args.from_spec_file:
        spec_path = Path(args.from_spec_file)
        if not spec_path.exists():
            err_json(
                SCRIPT,
                code="spec_not_found",
                message=f"Spec file not found: {spec_path}",
                why="Path does not exist",
                suggestion="Provide a valid --from-spec-file path",
                exit_code=2,
            )
        
        spec_urls = parse_openapi_spec(spec_path)
        host_urls.extend(spec_urls)
        logger.info("loaded_from_spec_file", extra={
            "correlation_id": correlation_id,
            "spec_path": str(spec_path),
            "host_urls_found": len(spec_urls),
        })
    
    # Load host URLs from spec URL
    if args.from_spec_url:
        # For now, we'll need to fetch the spec URL first
        # This would require implementing spec URL fetching logic
        err_json(
            SCRIPT,
            code="not_implemented",
            message="Spec URL fetching not yet implemented",
            why="URL fetching requires additional logic",
            suggestion="Use --from-spec-file for now",
            exit_code=2,
        )
    
    if not host_urls:
        err_json(
            SCRIPT,
            code="no_host_urls",
            message="No host URLs found to create instances for",
            why="No --host-url provided and no servers found in spec",
            suggestion="Provide --host-url or check spec file has servers array",
            exit_code=2,
        )
    
    if args.dry_run:
        logger.info("dry_run_mode", extra={
            "correlation_id": correlation_id,
            "app_id": args.app_id,
            "host_urls": host_urls,
        })
        ok_json(SCRIPT, {
            "dry_run": True,
            "app_id": args.app_id,
            "host_urls": host_urls,
            "instance_count": len(host_urls),
        })
        return
    
    # Create instances
    try:
        result = create_instances_batch(cfg, args.app_id, host_urls, args.verbose)
        
        # Extract created instance IDs
        created_instances = []
        if isinstance(result, dict):
            instances = result.get("instances", [])
            if isinstance(instances, list):
                created_instances = [
                    instance.get("instanceId", "") 
                    for instance in instances 
                    if isinstance(instance, dict)
                ]
        
        logger.info("instances_created", extra={
            "correlation_id": correlation_id,
            "app_id": args.app_id,
            "created_count": len(created_instances),
            "created_instances": created_instances,
        })
        
        # Write receipt
        receipt = {
            "applicationId": args.app_id,
            "createdInstanceIds": created_instances,
            "hostUrls": host_urls,
            "response": result,
        }
        write_receipt(out_dir, SCRIPT, receipt)
        
        ok_json(SCRIPT, {
            "applicationId": args.app_id,
            "createdInstanceIds": created_instances,
            "hostUrls": host_urls,
            "instanceCount": len(created_instances),
        })
        
    except Exception as e:
        logger.error("create_instances_failed", extra={
            "correlation_id": correlation_id,
            "app_id": args.app_id,
            "host_urls": host_urls,
            "error": str(e),
        })
        err_json(
            SCRIPT,
            code="creation_failed",
            message="Instance creation failed",
            why=str(e),
            suggestion="Check app-id and host URLs are valid",
            exit_code=3,
        )


if __name__ == "__main__":
    main()
