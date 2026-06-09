#!/usr/bin/env python3
"""Test workflow registration using existing spec files (bypass fetch).

This allows testing the register/reload logic without requiring network access
to fetch protected specs.

Usage:
  uv run python scripts/examples/test_workflow_register_only.py \
    --env TEST \
    --import-file config/private/importAPIBoomiTST.json \
    --mapping config/test_mapping.json \
    --env-prefix TESTBOOMI \
    --spec-dir config/private \
    --output-dir output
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

# Add lib to path
LIB_DIR = Path(__file__).resolve().parents[2] / "lib"
if str(LIB_DIR) not in sys.path:
    sys.path.insert(0, str(LIB_DIR))

from centralize_logging import get_logger, new_correlation_id, setup_logging  # noqa: E402
from common import (  # noqa: E402
    ensure_output_dir,
    err_json,
    load_config,
    ok_json,
    write_receipt,
)

logger = get_logger(__name__)
SCRIPT = "test_workflow_register_only"
SCRIPTS_DIR = Path(__file__).resolve().parents[1]


def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description="Test workflow registration with existing specs")
    p.add_argument("--env", required=True, help="Environment label (e.g., DEV, TEST)")
    p.add_argument("--import-file", required=True, help="Path to importAPIBoomi<ENV>.json")
    p.add_argument("--mapping", required=True, help="Path to <ENV>_mapping.json")
    p.add_argument("--env-prefix", required=True, help="Prefix for app names")
    p.add_argument("--spec-dir", required=True, help="Directory containing existing spec files")
    p.add_argument("--scan", action="store_true", help="Trigger scans after create/reload")
    p.add_argument("--spec-load-wait", type=int, default=20, help="Seconds to wait before host update")
    p.add_argument("--output-dir", default="", help="Output dir")
    p.add_argument("--create-mapping", action="store_true", help="Create empty mapping if missing")
    p.add_argument("--limit", type=int, default=None, help="Limit to first N APIs (for testing)")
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
    try:
        from urllib.parse import urlsplit
        parts = urlsplit(url)
        return f"{parts.scheme}://{parts.netloc}"
    except Exception:
        return url


def service_name_from_api_url(url: str) -> str:
    try:
        after_rest = url.split("/rest/", 1)[1]
        before_openapi = after_rest.rsplit("/openapi.json", 1)[0]
        return before_openapi.strip("/ ").replace("/", "_")
    except Exception:
        return "service"


def find_row(apps: list[dict[str, Any]], spec_url: str) -> dict[str, Any] | None:
    for row in apps:
        if isinstance(row, dict) and row.get("spec_url") == spec_url:
            return row
    return None


def write_mapping(path: Path, data: dict[str, Any]) -> None:
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def find_spec_file(spec_dir: Path, api_url: str) -> Path | None:
    """Find existing spec file matching the API URL.
    
    Matches filenames like:
    - "ESL Boomi TST Persons Swagger.json" for /rest/v1/persons/
    - "ESL Boomi TST DNA SCIM v2 Swagger.json" for /rest/dna/scim/v2/
    """
    service = service_name_from_api_url(api_url)
    
    # Get all JSON files (excluding auth/import files)
    available_files = [
        f for f in spec_dir.iterdir() 
        if f.is_file() 
        and f.suffix == ".json"
        and "auth" not in f.name.lower()
        and "import" not in f.name.lower()
        and "swagger" in f.name.lower()
    ]
    
    # Try to match by service name parts
    # For "v1_persons" -> look for "Persons"
    # For "dna_scim_v2" -> look for "DNA SCIM v2"
    service_parts = service.lower().split("_")
    
    for spec_file in available_files:
        file_lower = spec_file.name.lower()
        # Check if all significant service parts are in the filename
        # Skip version prefixes like "v1", "v2"
        significant_parts = [p for p in service_parts if not p.startswith("v") or len(p) > 2]
        
        if all(part in file_lower for part in significant_parts):
            logger.info("spec_file_found", extra={
                "api_url": api_url,
                "service": service,
                "spec_file": str(spec_file),
                "matched_parts": significant_parts
            })
            return spec_file
    
    # List files to help debug
    logger.warning("spec_file_not_found", extra={
        "api_url": api_url,
        "service": service,
        "service_parts": service_parts,
        "available": [f.name for f in available_files]
    })
    return None


def call_register(app_name: str, spec_file: str, host_url: str, output_dir: str, correlation_id: str) -> tuple[str, str] | None:
    cmd = [
        "uv", "run", "python",
        str(SCRIPTS_DIR / "register_app_with_host_and_spec.py"),
        "--app-name", app_name,
        "--host-url", host_url,
        "--spec-file", spec_file,
        "--output-dir", output_dir,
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
        "uv", "run", "python",
        str(SCRIPTS_DIR / "reload_spec.py"),
        "--app-id", app_id,
        "--instance-id", instance_id,
        "--spec-file", spec_file,
        "--output-dir", output_dir,
    ]
    if reload_options.get("retain_endpoint_configs"):
        cmd.append("--retain-endpoint-configs")
    if reload_options.get("retain_param_values"):
        cmd.append("--retain-param-values")
    if reload_options.get("remove_missing_endpoints"):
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
        "uv", "run", "python",
        str(SCRIPTS_DIR / "update_instance_host_url.py"),
        "--app-id", app_id,
        "--instance-id", instance_id,
        "--host-url", host_url,
        "--output-dir", output_dir,
    ]
    env = os.environ.copy()
    env["CORRELATION_ID"] = correlation_id
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, check=True, env=env)
        out = json.loads(proc.stdout or "{}")
        return bool(out.get("status") == "success")
    except subprocess.CalledProcessError as ex:
        logger.error("update_host_command_failed", extra={"correlation_id": correlation_id, "rc": ex.returncode, "stderr": (ex.stderr or "")[:300]})
        return False


def call_scan(app_id: str, instance_id: str, output_dir: str, correlation_id: str) -> str:
    cmd = [
        "uv", "run", "python",
        str(SCRIPTS_DIR / "run_scan.py"),
        "--app-id", app_id,
        "--instance-id", instance_id,
        "--output-dir", output_dir,
    ]
    env = os.environ.copy()
    env["CORRELATION_ID"] = correlation_id
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, check=True, env=env)
        out = json.loads(proc.stdout or "{}")
        if out.get("status") == "success":
            data = out.get("data", {})
            return data.get("scan_id") or ""
        return ""
    except subprocess.CalledProcessError:
        return ""


def main() -> None:
    setup_logging()
    correlation_id = new_correlation_id()
    args = parse_args()
    cfg = load_config()
    
    logger.info("test_workflow_started", extra={
        "correlation_id": correlation_id,
        "env": args.env,
        "import_file": args.import_file,
        "mapping": args.mapping,
    })
    
    # Load files
    import_path = Path(args.import_file)
    mapping_path = Path(args.mapping)
    spec_dir = Path(args.spec_dir)
    
    if not import_path.exists():
        err_json(SCRIPT, "file_not_found", f"Import file not found: {import_path}", "", "Check path", 2)
    if not spec_dir.exists():
        err_json(SCRIPT, "dir_not_found", f"Spec directory not found: {spec_dir}", "", "Check path", 2)
    
    import_data = load_json(import_path)
    
    if args.create_mapping and not mapping_path.exists():
        empty_mapping: dict[str, Any] = {"apps": []}
        write_mapping(mapping_path, empty_mapping)
        logger.info("mapping_created", extra={"correlation_id": correlation_id, "path": str(mapping_path)})
    
    if not mapping_path.exists():
        err_json(SCRIPT, "file_not_found", f"Mapping file not found: {mapping_path}", "", "Use --create-mapping or create file", 2)
    
    mapping: dict[str, Any] = load_json(mapping_path)
    apps = mapping.get("apps", [])
    if not isinstance(apps, list):
        apps = []
        mapping["apps"] = apps
    
    out_dir = ensure_output_dir(args.output_dir or cfg.apisec_output_dir)
    
    records = import_data.get("api")
    if not isinstance(records, list) or not records:
        err_json(SCRIPT, "import_invalid", "Import file missing 'api' list entries", "Unrecognized shape", "Ensure importAPIBoomi<ENV>.json has {\"api\": [ ... ]}", 2)
    
    assert isinstance(records, list)
    
    # Apply limit if specified
    if args.limit and args.limit > 0:
        records = records[:args.limit]
        logger.info("applying_limit", extra={"correlation_id": correlation_id, "limit": args.limit, "total": len(records)})
    
    summary: list[dict[str, Any]] = []
    successes = 0
    failures = 0
    
    for rec in records:
        if not isinstance(rec, dict):
            continue
        
        api_url = str(rec.get("apiURL", "")).strip()
        if not api_url:
            logger.error("import_record_invalid", extra={"correlation_id": correlation_id, "reason": "missing apiURL"})
            failures += 1
            summary.append({"spec_url": api_url, "status": "failed", "why": "missing apiURL"})
            continue
        
        # Find existing spec file
        spec_file_path = find_spec_file(spec_dir, api_url)
        if not spec_file_path:
            logger.error("spec_file_not_found", extra={"correlation_id": correlation_id, "api_url": api_url})
            failures += 1
            summary.append({"spec_url": api_url, "status": "failed", "why": "spec file not found"})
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
        
        service_name = service_name_from_api_url(api_url)
        resolved_app_name = row["app_name"].strip() or f"{args.env_prefix} - {service_name}"
        resolved_host_url = row["host_url"].strip() or origin_from_url(api_url)
        reload_options = row.get("reload_options", {})
        
        logger.info("processing_entry", extra={
            "correlation_id": correlation_id,
            "spec_url": api_url,
            "app_name": resolved_app_name,
            "has_ids": bool(row.get("app_id") and row.get("instance_id")),
        })
        
        app_id = str(row.get("app_id", "")).strip()
        instance_id = str(row.get("instance_id", "")).strip()
        created = False
        
        if app_id and instance_id:
            ok = call_reload(app_id, instance_id, str(spec_file_path), reload_options, str(out_dir), correlation_id)
            if not ok:
                failures += 1
                summary.append({"spec_url": api_url, "status": "failed", "why": "reload failed"})
                continue
        else:
            ids = call_register(resolved_app_name, str(spec_file_path), resolved_host_url, str(out_dir), correlation_id)
            if not ids:
                failures += 1
                summary.append({"spec_url": api_url, "status": "failed", "why": "create failed"})
                continue
            app_id, instance_id = ids
            row["app_id"] = app_id
            row["instance_id"] = instance_id
            created = True
            write_mapping(mapping_path, mapping)
        
        # Wait then update host url
        if args.spec_load_wait > 0 and instance_id:
            logger.info("waiting_for_spec_processing", extra={"correlation_id": correlation_id, "wait_seconds": args.spec_load_wait})
            time.sleep(args.spec_load_wait)
        
        ok = call_update_host(app_id, instance_id, resolved_host_url, str(out_dir), correlation_id)
        if not ok:
            logger.warning("host_update_failed", extra={"correlation_id": correlation_id, "app_id": app_id, "instance_id": instance_id})
        
        # Optional scan
        scan_id = ""
        if args.scan:
            scan_id = call_scan(app_id, instance_id, str(out_dir), correlation_id)
        
        successes += 1
        summary.append({
            "spec_url": api_url,
            "app_id": app_id,
            "instance_id": instance_id,
            "created": created,
            "scan_id": scan_id,
            "host_url": resolved_host_url,
            "status": "success",
        })
    
    write_mapping(mapping_path, mapping)
    
    receipt = {
        "env": args.env,
        "total": len(records),
        "successful": successes,
        "failed": failures,
        "results": summary,
    }
    write_receipt(out_dir, SCRIPT, receipt)
    
    status = "success" if failures == 0 else ("partial_success" if successes > 0 else "error")
    ok_json(SCRIPT, {"status": status, "summary": {"successful": successes, "failed": failures, "results": summary}})


if __name__ == "__main__":
    main()

