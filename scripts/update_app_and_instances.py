#!/usr/bin/env python3
"""Operational utilities: add instance and show details.

Rename/update flows will be added in FULL once endpoints are confirmed.
"""

from __future__ import annotations

import argparse
import sys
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

SCRIPT = "update_app_and_instances"
logger = get_logger(__name__)


def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description=SCRIPT)
    sub = p.add_subparsers(dest="command", required=True)

    add_inst = sub.add_parser("add-instance")
    add_inst.add_argument("--app-id", required=True)
    add_inst.add_argument("--host-url", required=True)
    add_inst.add_argument("--output-dir", default="")
    add_inst.add_argument("--verbose", action="store_true")
    add_inst.add_argument("--force", action="store_true")

    show_inst = sub.add_parser("show-instance")
    show_inst.add_argument("--app-id", required=True)
    show_inst.add_argument("--instance-id", required=True)
    show_inst.add_argument("--output-dir", default="")
    show_inst.add_argument("--verbose", action="store_true")
    show_inst.add_argument("--force", action="store_true")

    show_app = sub.add_parser("show-app")
    show_app.add_argument("--app-id", required=True)
    show_app.add_argument("--output-dir", default="")
    show_app.add_argument("--verbose", action="store_true")
    show_app.add_argument("--force", action="store_true")

    return p.parse_args()


def _dumps(d: Any) -> str:
    import json as _json

    return _json.dumps(d, ensure_ascii=False)


def main() -> None:
    setup_logging()
    correlation_id = new_correlation_id()
    
    args = parse_args()
    cfg: EnvConfig = load_config()
    
    logger.info("command_started", extra={
        "correlation_id": correlation_id,
        "script": SCRIPT,
        "command": args.command,
    })
    
    out_dir = ensure_output_dir(
        getattr(args, "output_dir", "") or cfg.apisec_output_dir,
        force=getattr(args, "force", False),
    )

    if args.command == "add-instance":
        logger.info("add_instance_started", extra={
            "correlation_id": correlation_id,
            "app_id": args.app_id,
            "host_url": args.host_url,
        })
        
        batch_url = f"{cfg.apisec_api_url}/applications/{args.app_id}/instances/batch"
        payload = {"instanceRequestItems": [{"hostUrl": args.host_url}]}
        curl_args = [
            "-sS",
            "-X",
            "POST",
            batch_url,
            "-H",
            auth_header(cfg.apisec_api_token),
            "-H",
            "Content-Type: application/json",
            "-d",
            _dumps(payload),
        ]
        res = curl_json_or_exit(SCRIPT, curl_args, verbose=getattr(args, "verbose", False))
        instance_ids = [
            i.get("instanceId", "") for i in res.get("instances", []) if isinstance(i, dict)
        ]
        
        logger.info("instance_added", extra={
            "correlation_id": correlation_id,
            "app_id": args.app_id,
            "host_url": args.host_url,
            "instance_ids": instance_ids,
        })
        
        receipt = {
            "applicationId": args.app_id,
            "hostUrl": args.host_url,
            "instanceIds": instance_ids,
        }
        write_receipt(out_dir, SCRIPT, receipt)
        ok_json(SCRIPT, receipt)
        return

    if args.command == "show-instance":
        logger.info("show_instance_started", extra={
            "correlation_id": correlation_id,
            "app_id": args.app_id,
            "instance_id": args.instance_id,
        })
        
        get_url = f"{cfg.apisec_api_url}/applications/{args.app_id}/instances/{args.instance_id}"
        curl_args = ["-sS", "-X", "GET", get_url, "-H", auth_header(cfg.apisec_api_token)]
        res = curl_json_or_exit(SCRIPT, curl_args, verbose=getattr(args, "verbose", False))
        
        logger.info("instance_details_retrieved", extra={
            "correlation_id": correlation_id,
            "app_id": args.app_id,
            "instance_id": args.instance_id,
        })
        
        write_receipt(out_dir, SCRIPT, res if isinstance(res, dict) else {"raw": res})
        ok_json(SCRIPT, res if isinstance(res, dict) else {"raw": res})
        return

    if args.command == "show-app":
        logger.info("show_app_started", extra={
            "correlation_id": correlation_id,
            "app_id": args.app_id,
        })
        
        get_url = f"{cfg.apisec_api_url}/applications/{args.app_id}"
        curl_args = ["-sS", "-X", "GET", get_url, "-H", auth_header(cfg.apisec_api_token)]
        res = curl_json_or_exit(SCRIPT, curl_args, verbose=getattr(args, "verbose", False))
        
        logger.info("app_details_retrieved", extra={
            "correlation_id": correlation_id,
            "app_id": args.app_id,
        })
        
        write_receipt(out_dir, SCRIPT, res if isinstance(res, dict) else {"raw": res})
        ok_json(SCRIPT, res if isinstance(res, dict) else {"raw": res})
        return


if __name__ == "__main__":
    main()
