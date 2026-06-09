#!/usr/bin/env python3
"""Check the status of a scan.

Usage:
    # Check specific scan
    uv run python ./scripts/check_scan_status.py \\
      --app-id <app-id> \\
      --instance-id <instance-id> \\
      --scan-id <scan-id>

    # Check most recent scan
    uv run python ./scripts/check_scan_status.py \\
      --app-id <app-id> \\
      --instance-id <instance-id>

Environment:
    APISEC_API_URL: APIsec API base URL
    APISEC_API_TOKEN: APIsec API token (Bearer prefix optional)
    APISEC_TENANT: Tenant URL for generating scan links

Exit codes:
    0: Success
    1: General error
    2: Invalid arguments
    3: API request failed
"""
from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

# Add lib to path for imports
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

SCRIPT = "check_scan_status"
logger = get_logger(__name__)


def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description=SCRIPT)
    p.add_argument("--app-id", required=True, help="Application ID")
    p.add_argument("--instance-id", required=True, help="Instance ID")
    p.add_argument("--scan-id", help="Scan ID (if not provided, checks most recent)")
    p.add_argument("--output-dir", default="", help="Output directory (default: output/)")
    p.add_argument("--verbose", action="store_true")
    p.add_argument("--force", action="store_true", help="Bypass output path guard")
    return p.parse_args()


def is_terminal_status(status: str) -> bool:
    """Check if scan status is terminal (scan is finished)."""
    status_lower = status.lower()
    return status_lower in {
        "complete", "completed", "success",
        "failed", "error",
        "cancelled", "canceled", "stopped",
        "abort_success", "abort_failed", "aborted"
    }


def main() -> None:
    setup_logging()
    correlation_id = new_correlation_id()
    
    args = parse_args()
    cfg: EnvConfig = load_config()
    
    logger.info("check_scan_status_started", extra={
        "correlation_id": correlation_id,
        "app_id": args.app_id,
        "instance_id": args.instance_id,
        "scan_id": args.scan_id,
    })
    
    out_dir = ensure_output_dir(args.output_dir or cfg.apisec_output_dir, force=args.force)
    
    # Validate required arguments
    if not args.app_id or not args.instance_id:
        err_json(
            SCRIPT,
            code="missing_arguments",
            message="Missing required arguments",
            why=f"app_id='{args.app_id}', instance_id='{args.instance_id}'",
            suggestion="Ensure APISEC_APP_ID and APISEC_INSTANCE_ID environment variables are exported",
            exit_code=2,
        )
    
    # Get scans list with pagination parameters
    scans_url = (
        f"{cfg.apisec_api_url}/applications/{args.app_id}"
        f"/instances/{args.instance_id}/scans"
        f"?page=0&pageSize=100"
    )
    
    get_args = [
        "-sS",
        "-X",
        "GET",
        scans_url,
        "-H",
        auth_header(cfg.apisec_api_token),
    ]
    
    logger.debug("fetching_scans_list", extra={
        "correlation_id": correlation_id,
        "url": scans_url,
    })
    
    response = curl_json_or_exit(SCRIPT, get_args, verbose=args.verbose)
    
    logger.debug("api_response_received", extra={
        "correlation_id": correlation_id,
        "response_type": type(response).__name__,
    })
    
    # Parse scans from response (direct format: {"scans": [...]})
    scans = response.get("scans", []) if isinstance(response, dict) else []
    
    logger.debug("scans_parsed", extra={
        "correlation_id": correlation_id,
        "scans_count": len(scans),
    })
    
    if not scans:
        err_json(
            SCRIPT,
            code="no_scans",
            message="No scans found for this instance",
            why=f"Instance {args.instance_id} has no scans yet",
            suggestion="Run a scan first using run_scan.py",
            exit_code=2,
        )
    
    # Find the target scan
    if args.scan_id:
        # Look for specific scan
        scan = next(
            (s for s in scans if s.get("scanId") == args.scan_id or s.get("id") == args.scan_id),
            None
        )
        if not scan:
            err_json(
                SCRIPT,
                code="scan_not_found",
                message=f"Scan {args.scan_id} not found",
                why=f"No scan with ID {args.scan_id} exists for this instance",
                suggestion="Check the scan ID or use --scan-id to specify a different scan",
                exit_code=2,
            )
    else:
        # Get most recent scan (first in list)
        scan = scans[0]
    
    # Extract scan details
    scan_id = scan.get("scanId") or scan.get("id")
    status = scan.get("status", "unknown")
    start_time = scan.get("startTime", "")
    last_update_time = scan.get("lastUpdateTime", "")
    is_complete = is_terminal_status(status)
    
    # Get execution summary if available
    execution_summary = scan.get("executionSummary", {})
    
    # Construct scan URL
    tenant = os.getenv("APISEC_TENANT", "").rstrip("/")
    scan_url = (
        f"{tenant}/application/{args.app_id}/instance/{args.instance_id}/scans/{scan_id}"
        if tenant else ""
    )
    
    logger.info("check_scan_status_completed", extra={
        "correlation_id": correlation_id,
        "scan_id": scan_id,
        "status": status,
        "is_complete": is_complete,
    })
    
    # Build response data
    data = {
        "scanId": scan_id,
        "status": status,
        "isComplete": is_complete,
        "startTime": start_time,
        "lastUpdateTime": last_update_time,
        "scanUrl": scan_url,
    }
    
    # Add execution summary if present
    if execution_summary:
        data["executionSummary"] = {
            "totalTestsExecuted": execution_summary.get("totalTestsExecuted", 0),
            "totalTestsPassed": execution_summary.get("totalTestsPassed", 0),
            "totalTestsFailed": execution_summary.get("totalTestsFailed", 0),
            "totalTestsSkipped": execution_summary.get("totalTestsSkipped", 0),
            "newDetections": execution_summary.get("newDetections", 0),
            "activeDetections": execution_summary.get("activeDetections", 0),
        }
    
    # Write receipt for audit trail
    receipt = {
        "applicationId": args.app_id,
        "instanceId": args.instance_id,
        "scanId": scan_id,
        "status": status,
        "isComplete": is_complete,
        "startTime": start_time,
        "lastUpdateTime": last_update_time,
        "scanUrl": scan_url,
        "correlation_id": correlation_id,
    }
    if execution_summary:
        receipt["executionSummary"] = data["executionSummary"]
    
    write_receipt(out_dir, SCRIPT, receipt)
    
    ok_json(SCRIPT, data)


if __name__ == "__main__":
    main()

