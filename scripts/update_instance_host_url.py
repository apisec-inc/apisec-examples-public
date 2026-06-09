#!/usr/bin/env python3
"""Update APIsec instance host URL after spec load or reload.

Usage:
  uv run python examples/python-scripts/scripts/update_instance_host_url.py \
    --app-id <app_id> --instance-id <instance_id> --host-url https://gateway.example.com
"""

from __future__ import annotations

import argparse
import json
import time
from typing import Any

from pathlib import Path
import sys

# Add examples lib to path for standalone execution
LIB_DIR = Path(__file__).resolve().parents[1] / "lib"
if str(LIB_DIR) not in sys.path:
    sys.path.insert(0, str(LIB_DIR))

from centralize_logging import get_logger, new_correlation_id, setup_logging  # noqa: E402
from common import (  # noqa: E402
    EnvConfig,
    curl_json_or_exit,
    err_json,
    load_config,
    ok_json,
    write_receipt,
)

logger = get_logger(__name__)
SCRIPT = "update_instance_host_url"


def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description="Update APIsec instance host URL")
    p.add_argument("--app-id", required=True, help="Application ID")
    p.add_argument("--instance-id", required=True, help="Instance ID")
    p.add_argument("--host-url", required=True, help="New host URL to set on the instance")
    p.add_argument("--retries", type=int, default=3, help="Retry attempts on transient failure")
    p.add_argument("--backoff-ms", type=int, default=500, help="Initial backoff in milliseconds")
    p.add_argument("--output-dir", default="output", help="Receipt output directory")
    p.add_argument("--verbose", action="store_true", help="Print curl stderr")
    return p.parse_args()


def build_endpoint(cfg: EnvConfig, app_id: str, instance_id: str) -> str:
    base = cfg.apisec_api_url.rstrip("/")
    return f"{base}/applications/{app_id}/instances/{instance_id}/updateInstanceHostUrl"


def perform_update(
    cfg: EnvConfig,
    app_id: str,
    instance_id: str,
    host_url: str,
    retries: int,
    backoff_ms: int,
    verbose: bool,
    correlation_id: str,
) -> dict[str, Any]:
    endpoint = build_endpoint(cfg, app_id, instance_id)
    payload = {
        "hostUrl": host_url,
        "instanceName": None,
        "updateStatus": True,
        "reachabilityHeaders": [],
    }
    curl_args = [
        "-sS",
        "-X",
        "PUT",
        "-H",
        "Content-Type: application/json",
        "-H",
        f"Authorization: {cfg.apisec_api_token}",
        endpoint,
        "-d",
        json.dumps(payload),
    ]

    attempt = 0
    delay = max(backoff_ms, 0) / 1000.0
    last_error = ""
    while attempt <= retries:
        logger.info(
            "instance_host_url_update_attempt",
            extra={
                "correlation_id": correlation_id,
                "attempt": attempt + 1,
                "retries": retries,
                "endpoint": endpoint,
                "host_url": host_url,
            },
        )
        try:
            response = curl_json_or_exit(SCRIPT, curl_args, verbose=verbose)
            logger.info(
                "instance_host_url_updated",
                extra={
                    "correlation_id": correlation_id,
                    "app_id": app_id,
                    "instance_id": instance_id,
                },
            )
            return {"status": "success", "response": response}
        except SystemExit as ex:
            # curl_json_or_exit already emitted structured error envelope; we retry here
            last_error = f"attempt {attempt + 1} failed (exit {ex.code})"
        except Exception as ex:  # pragma: no cover - defensive
            last_error = f"unexpected error: {type(ex).__name__}: {ex}"

        attempt += 1
        if attempt <= retries:
            time.sleep(delay)
            delay = delay * 4 if delay > 0 else 0.5

    return {"status": "error", "error": last_error}


def main() -> None:
    setup_logging()
    correlation_id = new_correlation_id()
    args = parse_args()
    cfg = load_config()

    logger.info(
        "update_instance_host_url_started",
        extra={
            "correlation_id": correlation_id,
            "app_id": args.app_id,
            "instance_id": args.instance_id,
            "host_url": args.host_url,
            "retries": args.retries,
        },
    )

    result = perform_update(
        cfg=cfg,
        app_id=args.app_id,
        instance_id=args.instance_id,
        host_url=args.host_url,
        retries=args.retries,
        backoff_ms=args.backoff_ms,
        verbose=args.verbose,
        correlation_id=correlation_id,
    )

    # Receipt
    write_receipt(
        Path(cfg.apisec_output_dir),
        SCRIPT,
        {
            "app_id": args.app_id,
            "instance_id": args.instance_id,
            "host_url": args.host_url,
            "result": result,
            "correlation_id": correlation_id,
        },
    )

    if result.get("status") == "success":
        ok_json(
            SCRIPT,
            {
                "app_id": args.app_id,
                "instance_id": args.instance_id,
                "host_url": args.host_url,
            },
        )
    else:
        err_json(
            SCRIPT,
            code="host_update_failed",
            message="Failed to update instance host URL after retries",
            why=str(result.get("error", "")),
            suggestion="Increase retries/backoff or verify APISEC_API_URL/token and instance status",
            exit_code=3,
        )


if __name__ == "__main__":
    main()


