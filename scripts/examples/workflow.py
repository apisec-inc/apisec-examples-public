#!/usr/bin/env python3
"""End-to-end workflow: iterate import file → fetch spec → create or reload → update host URL.

Inputs:
  --env:              Environment label (DEV/TEST/...)
  --import-file:      Path to config/private/importAPIBoomi<ENV>.json
  --mapping:          Path to config/<ENV>_mapping.json
  --env-prefix:       Prefix to include in derived app names (e.g., DEV)
  --token-url:        OAuth2 token URL for the environment
  --scan:             Trigger scan after create/reload (optional)
  --spec-load-wait:   Seconds to wait after load/reload before host update (default: 20)
  --output-dir:       Output directory (default: output/)
  --create-mapping:   Create empty mapping file if missing

Behavior:
  - Secrets remain in the import file and process memory; no secret files are written.
  - Mapping rows can have empty app_name/host_url on first run; IDs are written back after creation.
  - We never edit the spec; we always update instance host_url after each load/reload.
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

# Add examples lib to path
LIB_DIR = Path(__file__).resolve().parents[2] / "lib"
if str(LIB_DIR) not in sys.path:
    sys.path.insert(0, str(LIB_DIR))

from centralize_logging import get_logger, new_correlation_id, setup_logging  # noqa: E402
from common import (  # noqa: E402
    EnvConfig,
    ensure_output_dir,
    err_json,
    load_config,
    ok_json,
    write_receipt,
)

logger = get_logger(__name__)
SCRIPT = "workflow"
SCRIPTS_DIR = Path(__file__).resolve().parents[1]


def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description="APIsec onboarding workflow")
    p.add_argument("--env", required=True, help="Environment label (e.g., DEV, TEST)")
    p.add_argument("--import-file", required=True, help="Path to importAPIBoomi<ENV>.json")
    p.add_argument("--mapping", required=True, help="Path to <ENV>_mapping.json")
    p.add_argument("--env-prefix", required=True, help="Prefix to include in app names (e.g., DEV)")
    p.add_argument("--token-url", required=True, help="OAuth2 token URL (per environment)")
    p.add_argument("--scan", action="store_true", help="Trigger scans after create/reload")
    p.add_argument("--spec-load-wait", type=int, default=20, help="Seconds to wait before host update")
    p.add_argument("--output-dir", default="", help="Output dir (default: env or output)")
    p.add_argument("--create-mapping", action="store_true", help="Create empty mapping if missing")
    return p.parse_args()


def load_json(path: Path) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception as ex:
        err_json(
            SCRIPT,
            code="invalid_json",
            message=f"Failed to read JSON: {path}",
            why=str(ex),
            suggestion="Fix JSON syntax or path",
            exit_code=2,
        )


def origin_from_url(url: str) -> str:
    # e.g., https://host.domain/rest/... → https://host.domain
    try:
        from urllib.parse import urlsplit

        parts = urlsplit(url)
        return f"{parts.scheme}://{parts.netloc}"
    except Exception:
        return url


def service_name_from_api_url(url: str) -> str:
    # Extract path after '/rest/' up to '/openapi.json'
    try:
        after_rest = url.split("/rest/", 1)[1]
        before_openapi = after_rest.rsplit("/openapi.json", 1)[0]
        return before_openapi.strip("/ ")
    except Exception:
        return "service"


def ensure_mapping(path: Path, create_mapping: bool) -> dict[str, Any]:
    if not path.exists():
        if not create_mapping:
            err_json(
                SCRIPT,
                code="mapping_missing",
                message=f"Mapping file not found: {path}",
                why="Required mapping file is missing",
                suggestion="Pass --create-mapping to initialize an empty mapping",
                exit_code=2,
            )
        empty_mapping: dict[str, Any] = {"apps": []}
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(empty_mapping, indent=2) + "\n", encoding="utf-8")
        return empty_mapping
    
    data: dict[str, Any] = load_json(path)
    if not isinstance(data, dict) or "apps" not in data or not isinstance(data["apps"], list):
        err_json(
            SCRIPT,
            code="mapping_invalid",
            message=f"Mapping file has invalid shape: {path}",
            why="Expected an object with 'apps' list",
            suggestion="Fix file to: { \"apps\": [ ... ] }",
            exit_code=2,
        )
    return data


def find_row(apps: list[dict[str, Any]], spec_url: str) -> dict[str, Any] | None:
    for row in apps:
        if isinstance(row, dict) and row.get("spec_url") == spec_url:
            return row
    return None


def write_mapping(path: Path, data: dict[str, Any]) -> None:
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def call_fetch_spec(api_url: str, token_url: str, client_id: str, client_secret: str, scope: str, x_api_key: str, output_dir: str, correlation_id: str) -> str | None:
    # Build inline AUTH_JSON; do not log secrets
    auth_obj = {
        "type": "oauth2",
        "token_url": token_url,
        "client_id": client_id,
        "client_secret": client_secret,
        "scope": scope,
        "headers": {"x-api-key": x_api_key},
    }
    env = os.environ.copy()
    env["AUTH_JSON"] = json.dumps(auth_obj)
    env["CORRELATION_ID"] = correlation_id

    cmd = [
        "uv",
        "run",
        "python",
        str(SCRIPTS_DIR / "fetch_spec.py"),
        "--url",
        api_url,
        "--output-dir",
        output_dir,
    ]
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, check=True, env=env)
        out = json.loads(proc.stdout or "{}")
        if out.get("status") == "success":
            data = out.get("data", {})
            # fetch_spec returns {"file": "..."}
            return data.get("file") or data.get("output_file") or ""
        logger.error("fetch_failed", extra={"correlation_id": correlation_id, "api_url": api_url, "error": out.get("error", {})})
        return None
    except subprocess.CalledProcessError as ex:
        logger.error("fetch_command_failed", extra={"correlation_id": correlation_id, "rc": ex.returncode, "stderr": (ex.stderr or "")[:300]})
        return None
    except Exception as ex:  # pragma: no cover - defensive
        logger.error("fetch_unexpected_error", extra={"correlation_id": correlation_id, "error": str(ex)})
        return None


def call_register(app_name: str, spec_file: str, host_url: str, output_dir: str, correlation_id: str) -> tuple[str, str] | None:
    cmd = [
        "uv",
        "run",
        "python",
        str(SCRIPTS_DIR / "register_app_with_host_and_spec.py"),
        "--app-name",
        app_name,
        "--host-url",
        host_url,
        "--spec-file",
        spec_file,
        "--output-dir",
        output_dir,
    ]
    env = os.environ.copy()
    env["CORRELATION_ID"] = correlation_id
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, check=True, env=env)
        out = json.loads(proc.stdout or "{}")
        if out.get("status") == "success":
            data = out.get("data", {})
            app_id = data.get("applicationId") or data.get("app_id") or ""
            instance_ids = data.get("instanceIds") or []
            instance_id = instance_ids[0] if isinstance(instance_ids, list) and instance_ids else ""
            return (app_id, instance_id)
        logger.error("register_failed", extra={"correlation_id": correlation_id, "error": out.get("error", {})})
        return None
    except subprocess.CalledProcessError as ex:
        logger.error("register_command_failed", extra={"correlation_id": correlation_id, "rc": ex.returncode, "stderr": (ex.stderr or "")[:300]})
        return None


def call_reload(app_id: str, instance_id: str, spec_file: str, reload_options: dict[str, Any], output_dir: str, correlation_id: str) -> bool:
    cmd = [
        "uv",
        "run",
        "python",
        str(SCRIPTS_DIR / "reload_spec.py"),
        "--app-id",
        app_id,
        "--instance-id",
        instance_id,
        "--spec-file",
        spec_file,
        "--output-dir",
        output_dir,
    ]
    # Add reload flags explicitly
    if reload_options.get("retain_endpoint_configs", False):
        cmd.append("--retain-endpoint-configs")
    else:
        cmd.append("--no-retain-endpoint-configs")
    if reload_options.get("retain_param_values", False):
        cmd.append("--retain-param-values")
    else:
        cmd.append("--no-retain-param-values")
    if reload_options.get("remove_missing_endpoints", True):
        cmd.append("--remove-missing-endpoints")

    env = os.environ.copy()
    env["CORRELATION_ID"] = correlation_id
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, check=True, env=env)
        out = json.loads(proc.stdout or "{}")
        return bool(out.get("status") == "success")
    except subprocess.CalledProcessError as ex:
        logger.error("reload_command_failed", extra={"correlation_id": correlation_id, "rc": ex.returncode, "stderr": (ex.stderr or "")[:300]})
        return False


def call_update_host(app_id: str, instance_id: str, host_url: str, output_dir: str, correlation_id: str) -> bool:
    cmd = [
        "uv",
        "run",
        "python",
        str(SCRIPTS_DIR / "update_instance_host_url.py"),
        "--app-id",
        app_id,
        "--instance-id",
        instance_id,
        "--host-url",
        host_url,
        "--output-dir",
        output_dir,
    ]
    env = os.environ.copy()
    env["CORRELATION_ID"] = correlation_id
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, check=True, env=env)
        out = json.loads(proc.stdout or "{}")
        return bool(out.get("status") == "success")
    except subprocess.CalledProcessError as ex:
        logger.error("host_update_command_failed", extra={"correlation_id": correlation_id, "rc": ex.returncode, "stderr": (ex.stderr or "")[:300]})
        return False


def call_scan(app_id: str, instance_id: str, output_dir: str, correlation_id: str) -> str:
    cmd = [
        "uv",
        "run",
        "python",
        str(SCRIPTS_DIR / "run_scan.py"),
        "--app-id",
        app_id,
        "--instance-id",
        instance_id,
        "--output-dir",
        output_dir,
    ]
    env = os.environ.copy()
    env["CORRELATION_ID"] = correlation_id
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, check=True, env=env)
        out = json.loads(proc.stdout or "{}")
        if out.get("status") == "success":
            return out.get("data", {}).get("scan_id", "") or ""
        return ""
    except Exception:
        return ""


def main() -> None:
    setup_logging()
    correlation_id = new_correlation_id()
    args = parse_args()
    cfg: EnvConfig = load_config()

    logger.info(
        "workflow_started",
        extra={
            "correlation_id": correlation_id,
            "env": args.env,
            "import_file": args.import_file,
            "mapping": args.mapping,
            "scan": args.scan,
        },
    )

    out_dir = ensure_output_dir(args.output_dir or cfg.apisec_output_dir)
    import_data = load_json(Path(args.import_file))
    mapping_path = Path(args.mapping)
    mapping = ensure_mapping(mapping_path, create_mapping=args.create_mapping)
    apps = mapping.get("apps", [])

    # Expect import file to have {"api": [ ... ]}
    records = import_data.get("api") if isinstance(import_data, dict) else None
    if not isinstance(records, list) or not records:
        err_json(
            SCRIPT,
            code="import_invalid",
            message="Import file missing 'api' list entries",
            why="Unrecognized shape",
            suggestion="Ensure importAPIBoomi<ENV>.json has {\"api\": [ ... ]}",
            exit_code=2,
        )

    # Type narrowing for mypy after validation
    assert isinstance(records, list)

    summary: list[dict[str, Any]] = []
    successes = 0
    failures = 0

    for rec in records:
        if not isinstance(rec, dict):
            continue
        api_url = str(rec.get("apiURL", "")).strip()
        x_api_key = str(rec.get("x-api-key", "")).strip()
        client_id = str(rec.get("clientId", "")).strip()
        client_secret = str(rec.get("clientSecret", "")).strip()
        scope = str(rec.get("scope", "")).strip()
        if not api_url or not client_id or not client_secret or not scope:
            logger.error("import_record_invalid", extra={"correlation_id": correlation_id, "api_url": api_url})
            failures += 1
            summary.append({"spec_url": api_url, "status": "failed", "why": "missing required import fields"})
            continue

        row = find_row(apps, api_url)
        if row is None:
            row = {
                "spec_url": api_url,
                "app_name": "",
                "host_url": "",
                "reload_options": {
                    "retain_endpoint_configs": False,
                    "retain_param_values": False,
                    "remove_missing_endpoints": True,
                },
                "app_id": "",
                "instance_id": "",
            }
            apps.append(row)

        # Resolve values for this run (do not overwrite mapping defaults unless writing IDs)
        service_name = service_name_from_api_url(api_url)
        resolved_app_name = row["app_name"].strip() or f"{args.env_prefix} - {service_name}"
        resolved_host_url = row["host_url"].strip() or origin_from_url(api_url)
        reload_options = row.get("reload_options", {})

        logger.info(
            "processing_entry",
            extra={
                "correlation_id": correlation_id,
                "spec_url": api_url,
                "has_ids": bool(row.get("app_id") and row.get("instance_id")),
            },
        )

        # Fetch spec with inline auth
        spec_file = call_fetch_spec(
            api_url=api_url,
            token_url=args.token_url,
            client_id=client_id,
            client_secret=client_secret,
            scope=scope,
            x_api_key=x_api_key,
            output_dir=str(out_dir),
            correlation_id=correlation_id,
        )
        if not spec_file:
            failures += 1
            summary.append({"spec_url": api_url, "status": "failed", "why": "fetch failed"})
            continue

        app_id = str(row.get("app_id", "")).strip()
        instance_id = str(row.get("instance_id", "")).strip()
        created = False
        if app_id and instance_id:
            ok = call_reload(app_id, instance_id, spec_file, reload_options, str(out_dir), correlation_id)
            if not ok:
                failures += 1
                summary.append({"spec_url": api_url, "status": "failed", "why": "reload failed"})
                continue
        else:
            ids = call_register(resolved_app_name, spec_file, resolved_host_url, str(out_dir), correlation_id)
            if not ids:
                failures += 1
                summary.append({"spec_url": api_url, "status": "failed", "why": "create failed"})
                continue
            app_id, instance_id = ids
            row["app_id"] = app_id
            row["instance_id"] = instance_id
            created = True
            # Write IDs back immediately for idempotency
            write_mapping(mapping_path, mapping)

        # Wait then update host url
        if args.spec_load_wait > 0 and instance_id:
            time.sleep(args.spec_load_wait)
        ok = call_update_host(app_id, instance_id, resolved_host_url, str(out_dir), correlation_id)
        if not ok:
            logger.warning("host_update_failed", extra={"correlation_id": correlation_id, "app_id": app_id, "instance_id": instance_id})

        # Optional scan
        scan_id = ""
        if args.scan:
            scan_id = call_scan(app_id, instance_id, str(out_dir), correlation_id)

        successes += 1
        summary.append(
            {
                "spec_url": api_url,
                "app_id": app_id,
                "instance_id": instance_id,
                "created": created,
                "scan_id": scan_id,
                "host_url": resolved_host_url,
                "status": "success",
            }
        )

    # Save mapping updates (in case only updates occurred)
    write_mapping(mapping_path, mapping)

    # Receipt and final output
    receipt = {
        "env": args.env,
        "total": len(records),
        "successful": successes,
        "failed": failures,
        "results": summary,
    }
    write_receipt(out_dir, SCRIPT, receipt)

    status = "success" if failures == 0 else ("partial_success" if successes > 0 else "error")
    ok_json(SCRIPT, {"status": status, "summary": {"successful": successes, "failed": failures}})


if __name__ == "__main__":
    main()


