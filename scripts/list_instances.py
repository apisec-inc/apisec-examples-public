#!/usr/bin/env python3
"""List instances for applications.

This script provides two modes:
- List all instances across all applications
    NOTE: token scope precludes this
- List instances for a specific application
    TESTED: valid
    
Usage:
  # List all instances across all applications
  uv run python ./scripts/list_instances.py --all
  
  # List instances for specific application
  uv run python ./scripts/list_instances.py --app-id "${APISEC_APP_ID}"
  
  # Show in table format (default: JSON)
  uv run python ./scripts/list_instances.py --app-id "${APISEC_APP_ID}" --format table

Environment:
  APISEC_API_URL (default https://api.apisecapps.com/v1)
  APISEC_API_TOKEN ("Bearer " is NOT required)
  APISEC_OUTPUT_DIR (default "output/")
"""

from __future__ import annotations

import argparse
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

SCRIPT = "list_instances"
logger = get_logger(__name__)


def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description=SCRIPT)
    
    # Mode selection (mutually exclusive)
    mode_group = p.add_mutually_exclusive_group(required=True)
    mode_group.add_argument("--all", action="store_true", help="List all instances across all applications")
    mode_group.add_argument("--app-id", help="List instances for specific application")
    
    p.add_argument("--format", choices=["json", "table"], default="json", help="Output format")
    p.add_argument("--output-dir", default="", help="Output directory (default: output/)")
    p.add_argument("--verbose", action="store_true")
    p.add_argument("--force", action="store_true", help="Bypass output path guard")
    return p.parse_args()


def get_application_details(cfg: EnvConfig, app_id: str, verbose: bool = False) -> dict[str, Any] | None:
    """Get application details including instances."""
    url = f"{cfg.apisec_api_url}/applications/{app_id}"
    curl_args = [
        "-sS", "-X", "GET", url,
        "-H", auth_header(cfg.apisec_api_token),
    ]
    
    if verbose:
        curl_args.insert(1, "-v")
    
    try:
        return curl_json_or_exit(SCRIPT, curl_args, verbose=verbose)
    except Exception as e:
        logger.error("get_application_failed", extra={
            "app_id": app_id,
            "error": str(e),
        })
        return None


def get_all_applications(cfg: EnvConfig, verbose: bool = False) -> list[dict[str, Any]] | None:
    """Get all applications using the exact same parameters as NG Toolkit client."""
    # Use the exact same parameters as the NG Toolkit client
    url = f"{cfg.apisec_api_url}/applications"
    curl_args = [
        "-sS", "-X", "GET", url,
        "-H", auth_header(cfg.apisec_api_token),
        "-G",  # Enable query parameters
        "-d", "include=metadata",
        "-d", "pageSize=100",  # DEFAULT_PAGE_SIZE from NG Toolkit
    ]
    
    if verbose:
        curl_args.insert(1, "-v")
    
    try:
        response: dict[str, Any] = curl_json_or_exit(SCRIPT, curl_args, verbose=verbose)
        applications = response.get("applications", [])
        
        if applications:
            logger.info("applications_fetched", extra={
                "count": len(applications),
            })
            return list(applications)
        
        # If no applications in response, return empty list
        logger.warning("no_applications_found", extra={
            "response_keys": list(response.keys()) if isinstance(response, dict) else [],
        })
        return []
        
    except Exception as e:
        logger.error("get_all_applications_failed", extra={
            "error": str(e),
        })
        return None


def format_instance_table(instances: list[dict[str, Any]]) -> str:
    """Format instances as a table."""
    if not instances:
        return "No instances found."
    
    # Calculate column widths (handle None values)
    max_app_name = max(len(str(inst.get("app_name", "") or "")) for inst in instances)
    max_app_id = max(len(str(inst.get("app_id", "") or "")) for inst in instances)
    max_instance_name = max(len(str(inst.get("instance_name", "") or "")) for inst in instances)
    max_instance_id = max(len(str(inst.get("instance_id", "") or "")) for inst in instances)
    max_host_url = max(len(str(inst.get("host_url", "") or "")) for inst in instances)
    
    # Set minimum widths
    max_app_name = max(max_app_name, 10)
    max_app_id = max(max_app_id, 12)
    max_instance_name = max(max_instance_name, 14)
    max_instance_id = max(max_instance_id, 12)
    max_host_url = max(max_host_url, 9)
    
    # Create header
    header = f"{'App Name':<{max_app_name}} | {'App ID':<{max_app_id}} | {'Instance Name':<{max_instance_name}} | {'Instance ID':<{max_instance_id}} | {'Host URL':<{max_host_url}}"
    separator = "-" * len(header)
    
    # Create rows
    rows = [header, separator]
    for inst in instances:
        app_name = str(inst.get('app_name', '') or '')
        app_id = str(inst.get('app_id', '') or '')
        instance_name = str(inst.get('instance_name', '') or '')
        instance_id = str(inst.get('instance_id', '') or '')
        host_url = str(inst.get('host_url', '') or '')
        
        row = f"{app_name:<{max_app_name}} | {app_id:<{max_app_id}} | {instance_name:<{max_instance_name}} | {instance_id:<{max_instance_id}} | {host_url:<{max_host_url}}"
        rows.append(row)
    
    return "\n".join(rows)


def main() -> None:
    setup_logging()
    correlation_id = new_correlation_id()
    
    args = parse_args()
    cfg: EnvConfig = load_config()
    
    logger.info("list_instances_started", extra={
        "correlation_id": correlation_id,
        "list_all": args.all,
        "app_id": args.app_id,
        "format": args.format,
    })
    
    out_dir = ensure_output_dir(args.output_dir or cfg.apisec_output_dir, force=args.force)
    
    instances = []
    
    if args.all:
        # Get all applications and their instances
        logger.info("fetching_all_applications", extra={
            "correlation_id": correlation_id,
        })
        
        applications = get_all_applications(cfg, args.verbose)
        if not applications:
            err_json(
                SCRIPT,
                code="fetch_failed",
                message="Failed to fetch applications",
                why="API request failed or returned no data",
                suggestion="Check API token and network connectivity",
                exit_code=3,
            )
        
        # Get instances for each application
        for app in applications:
            app_id = app.get("applicationId", "")
            app_name = app.get("applicationName", "")
            
            if not app_id:
                continue
            
            logger.info("fetching_app_instances", extra={
                "correlation_id": correlation_id,
                "app_id": app_id,
                "app_name": app_name,
            })
            
            app_details = get_application_details(cfg, app_id, args.verbose)
            if app_details:
                app_instances = app_details.get("instances", [])
                for instance in app_instances:
                    instances.append({
                        "app_name": app_name,
                        "app_id": app_id,
                        "instance_name": instance.get("instanceName", ""),
                        "instance_id": instance.get("instanceId", ""),
                        "host_url": instance.get("hostUrl", ""),
                        "updated_at": instance.get("updatedAt", ""),
                    })
    
    else:
        # Get instances for specific application
        logger.info("fetching_app_instances", extra={
            "correlation_id": correlation_id,
            "app_id": args.app_id,
        })
        
        app_details = get_application_details(cfg, args.app_id, args.verbose)
        if not app_details:
            err_json(
                SCRIPT,
                code="app_not_found",
                message=f"Application not found: {args.app_id}",
                why="API request failed or application doesn't exist",
                suggestion="Check app-id is correct",
                exit_code=2,
            )
        
        app_name = app_details.get("applicationName", "")
        app_instances = app_details.get("instances", [])
        
        for instance in app_instances:
            instances.append({
                "app_name": app_name,
                "app_id": args.app_id,
                "instance_name": instance.get("instanceName", ""),
                "instance_id": instance.get("instanceId", ""),
                "host_url": instance.get("hostUrl", ""),
                "updated_at": instance.get("updatedAt", ""),
            })
    
    logger.info("instances_fetched", extra={
        "correlation_id": correlation_id,
        "instance_count": len(instances),
    })
    
    # Write receipt
    receipt = {
        "instance_count": len(instances),
        "instances": instances,
        "list_all": args.all,
        "app_id": args.app_id,
    }
    write_receipt(out_dir, SCRIPT, receipt)
    
    # Output results
    if args.format == "table":
        table_output = format_instance_table(instances)
        print(table_output)
    else:
        # JSON output
        ok_json(SCRIPT, {
            "instance_count": len(instances),
            "instances": instances,
        })


if __name__ == "__main__":
    main()
