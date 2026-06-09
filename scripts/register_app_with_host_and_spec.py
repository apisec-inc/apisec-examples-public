#!/usr/bin/env python3
"""Register an application from spec and explicitly add an instance with host URL.

Note: instance-name is accepted for future compatibility, but name update
endpoint is not guaranteed. We record it in the receipt if provided.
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
    err_json,
    load_config,
    ok_json,
    write_receipt,
)

SCRIPT = "register_app_with_host_and_spec"
logger = get_logger(__name__)


def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description=SCRIPT)
    p.add_argument("--app-name", required=True)
    p.add_argument("--host-url", required=True)
    g = p.add_mutually_exclusive_group(required=True)
    g.add_argument("--spec-file")
    g.add_argument("--spec-url")
    p.add_argument("--instance-name", default="")
    p.add_argument("--output-dir", default="")
    p.add_argument("--verbose", action="store_true")
    p.add_argument("--dry-run", action="store_true")
    p.add_argument("--force", action="store_true")
    return p.parse_args()


def _json_dumps(d: Any) -> str:
    import json as _json

    return _json.dumps(d, ensure_ascii=False)


def main() -> None:
    setup_logging()
    correlation_id = new_correlation_id()
    
    args = parse_args()
    cfg: EnvConfig = load_config()
    
    logger.info("register_app_with_host_started", extra={
        "correlation_id": correlation_id,
        "app_name": args.app_name,
        "host_url": args.host_url,
        "has_spec_file": args.spec_file is not None,
        "has_spec_url": args.spec_url is not None,
    })
    
    out_dir = ensure_output_dir(args.output_dir or cfg.apisec_output_dir, force=args.force)

    if args.dry_run:
        logger.info("dry_run_mode", extra={
            "correlation_id": correlation_id,
            "app_name": args.app_name,
            "host_url": args.host_url,
        })
        ok_json(
            SCRIPT,
            {"dry_run": True, "app_name": args.app_name, "host_url": args.host_url},
        )
        return

    # Step 1: register app from spec
    logger.info("registering_application", extra={
        "correlation_id": correlation_id,
        "app_name": args.app_name,
    })
    
    reg_url = f"{cfg.apisec_api_url}/applications/oas"
    curl_args = ["-sS", "-X", "POST", reg_url, "-H", auth_header(cfg.apisec_api_token)]
    if args.spec_file:
        pth = Path(args.spec_file)
        if not pth.exists():
            logger.error("spec_file_not_found", extra={
                "correlation_id": correlation_id,
                "spec_file": str(pth),
            })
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
            f"applicationName={args.app_name}",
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
            f"applicationName={args.app_name}",
            "-F",
            "origin=TENANT_PORTAL",
            "-F",
            f"oasUrl={args.spec_url}",
        ]
    reg = curl_json_or_exit(SCRIPT, curl_args, verbose=args.verbose)
    app_id = reg.get("applicationId") or reg.get("application_id")
    if not app_id:
        logger.error("application_id_missing", extra={
            "correlation_id": correlation_id,
            "app_name": args.app_name,
        })
        err_json(
            SCRIPT,
            code="missing_application_id",
            message="Registration response did not include applicationId",
            why="Server response schema may differ",
            suggestion="Retry and inspect with --verbose",
            exit_code=1,
        )
    
    logger.info("application_registered", extra={
        "correlation_id": correlation_id,
        "app_id": app_id,
        "app_name": args.app_name,
    })

    # Step 2: add explicit instance with host URL
    logger.info("adding_instance", extra={
        "correlation_id": correlation_id,
        "app_id": app_id,
        "host_url": args.host_url,
    })
    
    batch_url = f"{cfg.apisec_api_url}/applications/{app_id}/instances/batch"
    payload = {"instanceRequestItems": [{"hostUrl": args.host_url}]}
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
        _json_dumps(payload),
    ]
    batch = curl_json_or_exit(SCRIPT, curl_args2, verbose=args.verbose)
    instance_ids = [
        i.get("instanceId", "") for i in batch.get("instances", []) if isinstance(i, dict)
    ]
    
    logger.info("instance_added", extra={
        "correlation_id": correlation_id,
        "app_id": app_id,
        "host_url": args.host_url,
        "instance_ids": instance_ids,
    })

    receipt = {
        "applicationId": app_id,
        "applicationName": args.app_name,
        "instanceIds": instance_ids,
        "hostUrl": args.host_url,
        "instanceName": args.instance_name or None,
    }
    write_receipt(out_dir, SCRIPT, receipt)
    
    logger.info("register_app_with_host_completed", extra={
        "correlation_id": correlation_id,
        "app_id": app_id,
        "instance_ids": instance_ids,
    })
    
    ok_json(SCRIPT, receipt)


if __name__ == "__main__":
    main()
