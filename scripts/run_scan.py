#!/usr/bin/env python3
"""Trigger a scan for an instance; optionally wait and report terminal status.

Outputs scan URL for convenience: ${APISEC_TENANT}/application/{app}/instance/{inst}
"""

from __future__ import annotations

import argparse
import os
import sys
import time
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))
from centralize_logging import get_logger, new_correlation_id, setup_logging
from common import (
    EnvConfig,
    auth_header,
    curl_json_or_exit,
    ensure_output_dir,
    load_config,
    ok_json,
    write_receipt,
)

SCRIPT = "run_scan"
logger = get_logger(__name__)


def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description=SCRIPT)
    p.add_argument("--app-id", required=True)
    p.add_argument("--instance-id", required=True)
    p.add_argument("--endpoint-id", action="append", default=[])
    p.add_argument("--categories", action="append", default=[])
    p.add_argument("--auth-id")
    p.add_argument("--wait", action="store_true")
    p.add_argument("--timeout-sec", type=int, default=120)
    p.add_argument("--poll-interval-sec", type=int, default=10)
    p.add_argument("--output-dir", default="")
    p.add_argument("--verbose", action="store_true")
    p.add_argument("--force", action="store_true")
    return p.parse_args()


def main() -> None:
    setup_logging()
    correlation_id = new_correlation_id()
    
    args = parse_args()
    cfg: EnvConfig = load_config()
    
    logger.info("run_scan_started", extra={
        "correlation_id": correlation_id,
        "app_id": args.app_id,
        "instance_id": args.instance_id,
        "wait": args.wait,
        "endpoint_ids": args.endpoint_id if args.endpoint_id else [],
        "categories": args.categories if args.categories else [],
    })
    
    out_dir = ensure_output_dir(args.output_dir or cfg.apisec_output_dir, force=args.force)

    # Trigger
    post_url = f"{cfg.apisec_api_url}/applications/{args.app_id}/instances/{args.instance_id}/scan"
    payload: dict[str, Any] = {}
    if args.endpoint_id:
        payload["endpointIds"] = args.endpoint_id
    if args.categories:
        payload["categories"] = args.categories
    if args.auth_id:
        payload["scanWithAuthId"] = args.auth_id

    def _dumps(d: Any) -> str:
        import json as _json

        return _json.dumps(d, ensure_ascii=False)

    curl_args = [
        "-sS",
        "-X",
        "POST",
        post_url,
        "-H",
        auth_header(cfg.apisec_api_token),
        "-H",
        "Content-Type: application/json",
        "-d",
        _dumps(payload),
    ]

    logger.debug("triggering_scan", extra={
        "correlation_id": correlation_id,
        "app_id": args.app_id,
        "instance_id": args.instance_id,
        "payload_keys": list(payload.keys()),
    })

    res = curl_json_or_exit(SCRIPT, curl_args, verbose=args.verbose)
    scan_id = res.get("id") or res.get("scanId")
    
    logger.info("scan_triggered", extra={
        "correlation_id": correlation_id,
        "app_id": args.app_id,
        "instance_id": args.instance_id,
        "scan_id": scan_id,
    })

    # Enhanced receipt with scan parameters for better audit trail
    receipt = {
        "applicationId": args.app_id,
        "instanceId": args.instance_id,
        "scanId": scan_id,
        "scanParameters": {
            "endpointIds": args.endpoint_id if args.endpoint_id else [],
            "categories": args.categories if args.categories else [],
            "authId": args.auth_id,
            "waitForCompletion": args.wait,
            "timeoutSec": args.timeout_sec if args.wait else None,
            "pollIntervalSec": args.poll_interval_sec if args.wait else None,
        },
        "correlation_id": correlation_id,
    }
    write_receipt(out_dir, SCRIPT, receipt)

    if not args.wait or not scan_id:
        logger.info("run_scan_completed", extra={
            "correlation_id": correlation_id,
            "scan_id": scan_id,
            "status": "started",
            "wait": False,
        })
        ok_json(SCRIPT, {"scanId": scan_id, "status": "started"})
        return

    # Wait/poll
    logger.info("polling_scan_status", extra={
        "correlation_id": correlation_id,
        "scan_id": scan_id,
        "timeout_sec": args.timeout_sec,
        "poll_interval_sec": args.poll_interval_sec,
    })
    
    scans_url = (
        f"{cfg.apisec_api_url}/applications/{args.app_id}/instances/{args.instance_id}/scans"
        f"?page=0&pageSize=100"
    )
    deadline = time.time() + max(5, args.timeout_sec)
    status = "unknown"
    poll_count = 0
    while time.time() < deadline:
        poll_count += 1
        get_args = [
            "-sS",
            "-X",
            "GET",
            scans_url,
            "-H",
            auth_header(cfg.apisec_api_token),
        ]
        page = curl_json_or_exit(SCRIPT, get_args, verbose=args.verbose)
        scans = page.get("scans", []) if isinstance(page, dict) else []
        match = next((s for s in scans if (s.get("scanId") or s.get("id")) == scan_id), None)
        if match:
            status = match.get("status", status)
            logger.debug("scan_status_polled", extra={
                "correlation_id": correlation_id,
                "scan_id": scan_id,
                "status": status,
                "poll_count": poll_count,
            })
            # Check if status is terminal (scan finished)
            # Known terminal statuses from API:
            # - Complete/Completed: Normal completion
            # - Success: Successful completion
            # - Failed/Error: Scan failed
            # - Cancelled/Canceled/Stopped: User/system cancelled
            # - Abort_Success/Abort_Failed/Aborted: Scan aborted
            status_lower = status.lower()
            if status_lower in {
                "complete", "completed", "success",
                "failed", "error",
                "cancelled", "canceled", "stopped",
                "abort_success", "abort_failed", "aborted"
            }:
                logger.info("scan_terminal_status_reached", extra={
                    "correlation_id": correlation_id,
                    "scan_id": scan_id,
                    "status": status,
                    "poll_count": poll_count,
                })
                break
        time.sleep(max(2, args.poll_interval_sec))

    tenant = os.getenv("APISEC_TENANT", "").rstrip("/")
    # Construct direct URL to scan results in APIsec UI
    scan_url = f"{tenant}/application/{args.app_id}/instance/{args.instance_id}/scans/{scan_id}" if tenant else ""
    
    # Update receipt with final status if we waited
    if args.wait:
        final_receipt = {
            **receipt,  # Include original scan parameters
            "finalStatus": status,
            "pollCount": poll_count,
            "scanUrl": scan_url,
            "isComplete": status.lower() in {
                "complete", "completed", "success",
                "failed", "error",
                "cancelled", "canceled", "stopped",
                "abort_success", "abort_failed", "aborted"
            }
        }
        write_receipt(out_dir, SCRIPT, final_receipt)
    
    logger.info("run_scan_completed", extra={
        "correlation_id": correlation_id,
        "scan_id": scan_id,
        "status": status,
        "poll_count": poll_count if args.wait else 0,
        "scan_url": scan_url,
    })
    
    ok_json(
        SCRIPT,
        {
            "scanId": scan_id,
            "status": status,
            "applicationId": args.app_id,
            "instanceId": args.instance_id,
            "scanUrl": scan_url,
        },
    )


if __name__ == "__main__":
    main()
