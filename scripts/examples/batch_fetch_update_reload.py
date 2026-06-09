#!/usr/bin/env python3
"""Batch fetch → create or update → reload workflow with mapping file.

Why: Automates fetching protected specs and creating/reloading APIsec applications
with environment-specific naming, host URL overrides, and configuration retention.

Usage:
  # First run - create new apps and populate mapping file with IDs
  uv run python ./scripts/examples/batch_fetch_update_reload.py \
    --mapping config/app_mapping.json \
    --env-prefix TEST \
    --update-mapping

  # Subsequent runs - reload existing apps with fresh specs
  uv run python ./scripts/examples/batch_fetch_update_reload.py \
    --mapping config/app_mapping.json \
    --env-prefix TEST

  # With scanning enabled
  uv run python ./scripts/examples/batch_fetch_update_reload.py \
    --mapping config/app_mapping.json \
    --env-prefix PROD \
    --scan \
    --update-mapping

  # With OAuth token URL
  export OAUTH_TOKEN_URL="https://login.microsoftonline.com/tenant-guid/oauth2/v2.0/token"
  uv run python ./scripts/examples/batch_fetch_update_reload.py \
    --mapping config/app_mapping.json \
    --env-prefix DEV

Prerequisites:
  - APISEC_API_TOKEN environment variable set
  - Mapping file with API configurations
  - Auth config files for protected specs

Based on: Batch fetch-update-reload pattern for automated API onboarding
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

# Add lib and scripts to path
LIB_DIR = Path(__file__).resolve().parents[2] / "lib"
SCRIPTS_DIR = Path(__file__).resolve().parents[1]
for dir_path in [LIB_DIR, SCRIPTS_DIR]:
    if str(dir_path) not in sys.path:
        sys.path.insert(0, str(dir_path))

from centralize_logging import get_logger, new_correlation_id, setup_logging
from common import EnvConfig, load_config, write_receipt

SCRIPT = "batch_fetch_update_reload"
logger = get_logger(__name__)


def construct_app_url(cfg: EnvConfig, app_id: str, instance_id: str) -> str:
    """Construct APIsec UI URL for application/instance.
    
    Why: Provides direct link to view/manage app in APIsec UI.
    
    Args:
        cfg: Environment configuration
        app_id: Application ID
        instance_id: Instance ID
        
    Returns:
        Full URL to application/instance in APIsec UI
    """
    # Extract base host from API URL (e.g., https://api.apisecapps.com/v1 -> https://api.apisecapps.com)
    base_host = cfg.apisec_host.rstrip("/")
    
    if app_id and instance_id:
        return f"{base_host}/application/{app_id}/instance/{instance_id}"
    elif app_id:
        return f"{base_host}/application/{app_id}"
    else:
        return ""


def update_instance_host_url(
    cfg: EnvConfig, app_id: str, instance_id: str, host_url: str, correlation_id: str
) -> bool:
    """Update instance host URL via APIsec API.
    
    Why: Overwrites the instance's host URL with the reachable external URL from mapping file.
    
    Args:
        cfg: Environment configuration
        app_id: Application ID
        instance_id: Instance ID
        host_url: New host URL to set for the instance
        correlation_id: Correlation ID for logging
        
    Returns:
        True if update successful, False otherwise
    """
    logger.info(
        "updating_instance_host_url",
        extra={
            "correlation_id": correlation_id,
            "app_id": app_id,
            "instance_id": instance_id,
            "host_url": host_url,
        },
    )

    # Construct API endpoint
    api_url = cfg.apisec_api_url.rstrip("/")
    endpoint = f"{api_url}/applications/{app_id}/instances/{instance_id}/updateInstanceHostUrl"

    # Build curl command
    cmd = [
        "curl",
        "-X", "PUT",
        endpoint,
        "-H", "Content-Type: application/json",
        "-H", f"Authorization: {cfg.apisec_api_token}",
        "-d", json.dumps({
            "hostUrl": host_url,
            "instanceName": None,
            "updateStatus": True,
            "reachabilityHeaders": []
        }),
        "-s",  # Silent mode
    ]

    try:
        result = subprocess.run(cmd, capture_output=True, text=True, check=False)
        
        if result.returncode == 0:
            # Try to parse response
            try:
                response = json.loads(result.stdout) if result.stdout else {}
                logger.info(
                    "instance_host_url_updated",
                    extra={
                        "correlation_id": correlation_id,
                        "app_id": app_id,
                        "instance_id": instance_id,
                        "response": response,
                    },
                )
                return True
            except json.JSONDecodeError:
                # API might return non-JSON success response
                logger.info(
                    "instance_host_url_updated",
                    extra={
                        "correlation_id": correlation_id,
                        "app_id": app_id,
                        "instance_id": instance_id,
                        "response_text": result.stdout[:200],
                    },
                )
                return True
        else:
            logger.warning(
                "instance_host_url_update_failed",
                extra={
                    "correlation_id": correlation_id,
                    "app_id": app_id,
                    "instance_id": instance_id,
                    "returncode": result.returncode,
                    "stderr": result.stderr[:200] if result.stderr else "",
                },
            )
            return False
    except Exception as e:
        logger.warning(
            "instance_host_url_update_error",
            extra={
                "correlation_id": correlation_id,
                "app_id": app_id,
                "instance_id": instance_id,
                "error": str(e),
            },
        )
        return False


@dataclass
class AppEntry:
    """Single API application entry from mapping file.
    
    Why: Structured representation of mapping file entries with validation.
    """

    spec_url: str
    app_name: str
    host_url: str
    auth_config_path: str
    reload_options: dict[str, bool]
    app_id: str = ""
    instance_id: str = ""
    original_index: int = 0


@dataclass
class ProcessingResult:
    """Result of processing a single API entry.
    
    Why: Captures success/failure state with detailed context for reporting.
    """

    app_entry: AppEntry
    status: str  # success, failed_fetch, failed_create, failed_reload, failed_scan
    operation: str  # fetch, create, reload, scan
    error_message: str = ""
    spec_file: str = ""
    app_id: str = ""
    instance_id: str = ""
    scan_id: str = ""
    app_url: str = ""  # UI URL to view app/instance


@dataclass
class BatchResult:
    """Overall result of batch processing.
    
    Why: Provides structured summary for JSON output and audit trail.
    """

    status: str
    total_apis: int
    successful_operations: int
    failed_operations: int
    results: list[dict[str, Any]] = field(default_factory=list)
    mapping_updated: bool = False


def parse_args() -> argparse.Namespace:
    """Parse command-line arguments.
    
    Why: Provides flexible configuration with explicit flags for safety-critical operations.
    
    Returns:
        Parsed arguments with mapping file path and options
    """
    p = argparse.ArgumentParser(
        description="Batch fetch → create/update → reload workflow for multiple APIs",
        epilog="Example: uv run python scripts/examples/batch_fetch_update_reload.py "
               "--mapping config/app_mapping.json --env-prefix TEST --update-mapping",
    )
    p.add_argument(
        "--mapping",
        required=True,
        help="Path to app_mapping.json file with API configurations",
    )
    p.add_argument(
        "--env-prefix",
        help="Environment prefix to add to application names (e.g., 'TEST Users API', 'STAGING My API')",
    )
    p.add_argument(
        "--scan",
        action="store_true",
        help="Trigger scans after create/reload operations (opt-in)",
    )
    p.add_argument(
        "--update-mapping",
        action="store_true",
        help="Update mapping file with new app_id and instance_id values (REQUIRED for safety)",
    )
    p.add_argument(
        "--output-dir",
        default="",
        help="Output directory for receipts (default: output/)",
    )
    p.add_argument(
        "--oauth-token-url",
        help="OAuth token URL for OAuth-protected specs (overrides OAUTH_TOKEN_URL env var)",
    )
    p.add_argument(
        "--verbose",
        action="store_true",
        help="Enable verbose logging",
    )
    p.add_argument(
        "--spec-load-wait",
        type=int,
        default=0,
        help="Seconds to wait after create/reload for spec to load before updating host URL (default: 20, 0 to use env var)",
    )
    return p.parse_args()


def load_mapping_file(mapping_path: Path, correlation_id: str) -> list[AppEntry]:
    """Load and parse mapping file into AppEntry objects.
    
    Why: Validates mapping file structure and provides clear error messages.
    
    Args:
        mapping_path: Path to mapping JSON file
        correlation_id: Correlation ID for logging
        
    Returns:
        List of validated AppEntry objects
        
    Raises:
        SystemExit: If mapping file is invalid
    """
    logger.info(
        "loading_mapping_file",
        extra={"correlation_id": correlation_id, "path": str(mapping_path)},
    )

    if not mapping_path.exists():
        logger.error(
            "mapping_file_not_found",
            extra={"correlation_id": correlation_id, "path": str(mapping_path)},
        )
        print(
            json.dumps(
                {
                    "script": SCRIPT,
                    "status": "error",
                    "error": {
                        "code": "mapping_file_not_found",
                        "message": f"Mapping file not found: {mapping_path}",
                        "suggestion": "Create mapping file from config/app_mapping.example.json",
                    },
                }
            )
        )
        sys.exit(2)

    try:
        with mapping_path.open("r", encoding="utf-8") as f:
            data = json.load(f)
    except json.JSONDecodeError as e:
        logger.error(
            "mapping_file_invalid_json",
            extra={"correlation_id": correlation_id, "error": str(e)},
        )
        print(
            json.dumps(
                {
                    "script": SCRIPT,
                    "status": "error",
                    "error": {
                        "code": "mapping_file_invalid_json",
                        "message": f"Invalid JSON in mapping file: {e}",
                        "suggestion": "Validate JSON syntax using a JSON validator",
                    },
                }
            )
        )
        sys.exit(2)

    if "apps" not in data or not isinstance(data["apps"], list):
        logger.error(
            "mapping_file_missing_apps",
            extra={"correlation_id": correlation_id},
        )
        print(
            json.dumps(
                {
                    "script": SCRIPT,
                    "status": "error",
                    "error": {
                        "code": "mapping_file_missing_apps",
                        "message": "Mapping file must contain 'apps' array",
                        "suggestion": "See config/app_mapping.example.json for correct format",
                    },
                }
            )
        )
        sys.exit(2)

    entries = []
    for idx, app in enumerate(data["apps"]):
        try:
            entry = AppEntry(
                spec_url=app["spec_url"],
                app_name=app["app_name"],
                host_url=app["host_url"],
                auth_config_path=app["auth_config_path"],
                reload_options=app.get("reload_options", {}),
                app_id=app.get("app_id", ""),
                instance_id=app.get("instance_id", ""),
                original_index=idx,
            )
            entries.append(entry)
        except KeyError as e:
            logger.error(
                "mapping_entry_missing_field",
                extra={
                    "correlation_id": correlation_id,
                    "index": idx,
                    "missing_field": str(e),
                },
            )
            print(
                json.dumps(
                    {
                        "script": SCRIPT,
                        "status": "error",
                        "error": {
                            "code": "mapping_entry_invalid",
                            "message": f"Entry {idx} missing required field: {e}",
                            "suggestion": "Ensure all entries have: spec_url, app_name, host_url, auth_config_path",
                        },
                    }
                )
            )
            sys.exit(2)

    logger.info(
        "mapping_file_loaded",
        extra={"correlation_id": correlation_id, "app_count": len(entries)},
    )

    return entries


def update_mapping_file(
    mapping_path: Path, entries: list[AppEntry], results: list[ProcessingResult], correlation_id: str
) -> bool:
    """Update mapping file with new app_id and instance_id values.
    
    Why: Captures IDs from newly created apps so subsequent runs can reload them.
    
    Args:
        mapping_path: Path to mapping JSON file
        entries: Original AppEntry objects
        results: Processing results with updated IDs
        correlation_id: Correlation ID for logging
        
    Returns:
        True if update successful, False otherwise
    """
    logger.info(
        "updating_mapping_file",
        extra={"correlation_id": correlation_id, "path": str(mapping_path)},
    )

    # Load current file
    with mapping_path.open("r", encoding="utf-8") as f:
        data = json.load(f)

    # Update entries with new IDs
    updated_count = 0
    for result in results:
        if result.status == "success" and result.app_id and result.instance_id:
            idx = result.app_entry.original_index
            if idx < len(data["apps"]):
                data["apps"][idx]["app_id"] = result.app_id
                data["apps"][idx]["instance_id"] = result.instance_id
                updated_count += 1
                logger.info(
                    "mapping_entry_updated",
                    extra={
                        "correlation_id": correlation_id,
                        "index": idx,
                        "app_name": result.app_entry.app_name,
                        "app_id": result.app_id,
                    },
                )

    # Write back to file with pretty formatting
    with mapping_path.open("w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)
        f.write("\n")

    logger.info(
        "mapping_file_updated",
        extra={
            "correlation_id": correlation_id,
            "updated_count": updated_count,
        },
    )

    return True


def fetch_spec(
    spec_url: str, auth_config: str, output_dir: str, oauth_token_url: str | None, correlation_id: str
) -> str | None:
    """Fetch OpenAPI spec from protected URL.
    
    Why: Wraps fetch_spec.py script to retrieve protected specs with auth.
    
    Args:
        spec_url: URL to fetch spec from
        auth_config: Path to auth config JSON
        output_dir: Output directory for spec file
        oauth_token_url: Optional OAuth token URL
        correlation_id: Correlation ID for logging
        
    Returns:
        Path to downloaded spec file, or None if fetch failed
    """
    logger.info(
        "fetching_spec",
        extra={"correlation_id": correlation_id, "url": spec_url},
    )

    cmd = [
        "uv",
        "run",
        "python",
        str(SCRIPTS_DIR / "fetch_spec.py"),
        "--url",
        spec_url,
        "--auth-from",
        auth_config,
        "--output-dir",
        output_dir,
    ]

    if oauth_token_url:
        env = os.environ.copy()
        env["OAUTH_TOKEN_URL"] = oauth_token_url
    else:
        env = None

    try:
        result = subprocess.run(cmd, capture_output=True, text=True, check=True, env=env)
        output = json.loads(result.stdout)

        if output.get("status") == "success":
            data = output.get("data", {})
            spec_file = data.get("output_file", "") if isinstance(data, dict) else ""
            logger.info(
                "spec_fetched",
                extra={
                    "correlation_id": correlation_id,
                    "spec_file": spec_file,
                },
            )
            return str(spec_file) if spec_file else None
        else:
            logger.error(
                "spec_fetch_failed",
                extra={
                    "correlation_id": correlation_id,
                    "error": output.get("error", {}),
                },
            )
            return None
    except subprocess.CalledProcessError as e:
        logger.error(
            "spec_fetch_command_failed",
            extra={
                "correlation_id": correlation_id,
                "returncode": e.returncode,
                "stderr": e.stderr,
            },
        )
        return None
    except json.JSONDecodeError as e:
        logger.error(
            "spec_fetch_invalid_output",
            extra={"correlation_id": correlation_id, "error": str(e)},
        )
        return None


def create_app(
    cfg: EnvConfig,
    app_name: str,
    spec_file: str,
    host_url: str,
    output_dir: str,
    wait_seconds: int,
    correlation_id: str,
) -> tuple[str, str] | None:
    """Create new application in APIsec.
    
    Why: Wraps register_app_from_spec.py to create apps with host URL override.
    
    Args:
        cfg: Environment configuration
        app_name: Application name (with environment prefix if applicable)
        spec_file: Path to OpenAPI spec file
        host_url: Host URL override
        output_dir: Output directory for receipts
        wait_seconds: Seconds to wait for spec to load before updating host URL
        correlation_id: Correlation ID for logging
        
    Returns:
        Tuple of (app_id, instance_id), or None if creation failed
    """
    logger.info(
        "creating_app",
        extra={
            "correlation_id": correlation_id,
            "app_name": app_name,
            "host_url": host_url,
        },
    )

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

    try:
        result = subprocess.run(cmd, capture_output=True, text=True, check=True)
        output = json.loads(result.stdout)

        if output.get("status") == "success":
            data = output.get("data", {})
            app_id = data.get("applicationId", "")
            instance_ids = data.get("instanceIds", [])
            instance_id = instance_ids[0] if instance_ids and len(instance_ids) > 0 else ""
            
            # Fallback: If no instance_id returned, query the application to get instances
            if app_id and not instance_id:
                logger.info(
                    "querying_for_instance_id",
                    extra={
                        "correlation_id": correlation_id,
                        "app_id": app_id,
                    },
                )
                # Use get_apps_instances pattern to fetch instances
                query_cmd = [
                    "uv",
                    "run",
                    "python",
                    str(SCRIPTS_DIR / "list_instances.py"),
                    "--app-id",
                    app_id,
                    "--format",
                    "json",
                ]
                try:
                    query_result = subprocess.run(query_cmd, capture_output=True, text=True, check=True)
                    query_output = json.loads(query_result.stdout)
                    if query_output.get("status") == "success":
                        instances = query_output.get("data", {}).get("instances", [])
                        if instances and len(instances) > 0:
                            instance_id = instances[0].get("instance_id", "")
                            logger.info(
                                "instance_id_found",
                                extra={
                                    "correlation_id": correlation_id,
                                    "app_id": app_id,
                                    "instance_id": instance_id,
                                },
                            )
                except Exception as e:
                    logger.warning(
                        "instance_query_failed",
                        extra={
                            "correlation_id": correlation_id,
                            "app_id": app_id,
                            "error": str(e),
                        },
                    )
            
            logger.info(
                "app_created",
                extra={
                    "correlation_id": correlation_id,
                    "app_id": app_id,
                    "instance_id": instance_id,
                    "has_instance_id": bool(instance_id),
                },
            )
            
            # Wait for spec to load, then update host URL
            if instance_id and wait_seconds > 0:
                logger.info(
                    "waiting_for_spec_load",
                    extra={
                        "correlation_id": correlation_id,
                        "wait_seconds": wait_seconds,
                    },
                )
                time.sleep(wait_seconds)
                
                # Update instance host URL
                update_instance_host_url(cfg, app_id, instance_id, host_url, correlation_id)
            
            return (app_id, instance_id)
        else:
            logger.error(
                "app_creation_failed",
                extra={
                    "correlation_id": correlation_id,
                    "error": output.get("error", {}),
                },
            )
            return None
    except subprocess.CalledProcessError as e:
        logger.error(
            "app_creation_command_failed",
            extra={
                "correlation_id": correlation_id,
                "returncode": e.returncode,
                "stderr": e.stderr,
            },
        )
        return None
    except json.JSONDecodeError as e:
        logger.error(
            "app_creation_invalid_output",
            extra={"correlation_id": correlation_id, "error": str(e)},
        )
        return None


def reload_spec(
    app_id: str,
    instance_id: str,
    spec_file: str,
    reload_opts: dict[str, bool],
    output_dir: str,
    correlation_id: str,
) -> bool:
    """Reload OpenAPI spec for existing application instance.
    
    Why: Wraps reload_spec.py to update existing apps with fresh specs.
    
    Args:
        app_id: Application ID
        instance_id: Instance ID
        spec_file: Path to OpenAPI spec file
        reload_opts: Reload options (retain configs, params, remove missing)
        output_dir: Output directory for receipts
        correlation_id: Correlation ID for logging
        
    Returns:
        True if reload successful, False otherwise
    """
    logger.info(
        "reloading_spec",
        extra={
            "correlation_id": correlation_id,
            "app_id": app_id,
            "instance_id": instance_id,
        },
    )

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

    # Add reload options
    if reload_opts.get("retain_endpoint_configs", False):
        cmd.append("--retain-endpoint-configs")
    else:
        cmd.append("--no-retain-endpoint-configs")

    if reload_opts.get("retain_param_values", False):
        cmd.append("--retain-param-values")
    else:
        cmd.append("--no-retain-param-values")

    if reload_opts.get("remove_missing_endpoints", True):
        cmd.append("--remove-missing-endpoints")
    else:
        cmd.append("--no-remove-missing-endpoints")

    try:
        result = subprocess.run(cmd, capture_output=True, text=True, check=True)
        output = json.loads(result.stdout)

        if output.get("status") == "success":
            logger.info(
                "spec_reloaded",
                extra={
                    "correlation_id": correlation_id,
                    "app_id": app_id,
                    "instance_id": instance_id,
                },
            )
            return True
        else:
            logger.error(
                "spec_reload_failed",
                extra={
                    "correlation_id": correlation_id,
                    "error": output.get("error", {}),
                },
            )
            return False
    except subprocess.CalledProcessError as e:
        logger.error(
            "spec_reload_command_failed",
            extra={
                "correlation_id": correlation_id,
                "returncode": e.returncode,
                "stderr": e.stderr,
            },
        )
        return False
    except json.JSONDecodeError as e:
        logger.error(
            "spec_reload_invalid_output",
            extra={"correlation_id": correlation_id, "error": str(e)},
        )
        return False


def trigger_scan(
    app_id: str, instance_id: str, output_dir: str, correlation_id: str
) -> str | None:
    """Trigger security scan for application instance.
    
    Why: Wraps run_scan.py to initiate scans after create/reload operations.
    
    Args:
        app_id: Application ID
        instance_id: Instance ID
        output_dir: Output directory for receipts
        correlation_id: Correlation ID for logging
        
    Returns:
        Scan ID if successful, None otherwise
    """
    logger.info(
        "triggering_scan",
        extra={
            "correlation_id": correlation_id,
            "app_id": app_id,
            "instance_id": instance_id,
        },
    )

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

    try:
        result = subprocess.run(cmd, capture_output=True, text=True, check=True)
        output = json.loads(result.stdout)

        if output.get("status") == "success":
            data = output.get("data", {})
            scan_id = data.get("scanId", "") if isinstance(data, dict) else ""
            logger.info(
                "scan_triggered",
                extra={
                    "correlation_id": correlation_id,
                    "scan_id": scan_id,
                },
            )
            return str(scan_id) if scan_id else None
        else:
            logger.error(
                "scan_trigger_failed",
                extra={
                    "correlation_id": correlation_id,
                    "error": output.get("error", {}),
                },
            )
            return None
    except subprocess.CalledProcessError as e:
        logger.error(
            "scan_trigger_command_failed",
            extra={
                "correlation_id": correlation_id,
                "returncode": e.returncode,
                "stderr": e.stderr,
            },
        )
        return None
    except json.JSONDecodeError as e:
        logger.error(
            "scan_trigger_invalid_output",
            extra={"correlation_id": correlation_id, "error": str(e)},
        )
        return None


def process_api_entry(
    cfg: EnvConfig,
    entry: AppEntry,
    env_prefix: str | None,
    trigger_scans: bool,
    output_dir: str,
    oauth_token_url: str | None,
    wait_seconds: int,
    correlation_id: str,
) -> ProcessingResult:
    """Process a single API entry through the complete workflow.
    
    Why: Orchestrates fetch → create/reload → scan for one API with error handling.
    
    Args:
        cfg: Environment configuration (for constructing URLs)
        entry: API entry from mapping file
        env_prefix: Optional environment prefix for app name
        trigger_scans: Whether to trigger scans after operations
        output_dir: Output directory for receipts
        oauth_token_url: Optional OAuth token URL
        wait_seconds: Seconds to wait for spec to load before updating host URL
        correlation_id: Correlation ID for logging
        
    Returns:
        ProcessingResult with operation status and details
    """
    app_name = f"{env_prefix} {entry.app_name}" if env_prefix else entry.app_name

    logger.info(
        "processing_api_entry",
        extra={
            "correlation_id": correlation_id,
            "app_name": app_name,
            "has_app_id": bool(entry.app_id),
        },
    )

    # Step 1: Fetch spec
    spec_file = fetch_spec(
        entry.spec_url, entry.auth_config_path, output_dir, oauth_token_url, correlation_id
    )
    if not spec_file:
        return ProcessingResult(
            app_entry=entry,
            status="failed_fetch",
            operation="fetch",
            error_message="Failed to fetch OpenAPI spec",
            app_url="",
        )

    # Step 2: Create or reload
    if entry.app_id and entry.instance_id:
        # Reload existing app
        success = reload_spec(
            entry.app_id,
            entry.instance_id,
            spec_file,
            entry.reload_options,
            output_dir,
            correlation_id,
        )
        if not success:
            app_url = construct_app_url(cfg, entry.app_id, entry.instance_id)
            return ProcessingResult(
                app_entry=entry,
                status="failed_reload",
                operation="reload",
                error_message="Failed to reload spec",
                spec_file=spec_file,
                app_id=entry.app_id,
                instance_id=entry.instance_id,
                app_url=app_url,
            )

        app_id = entry.app_id
        instance_id = entry.instance_id
        operation = "reload"
        
        # Wait for spec to reload, then update host URL
        if wait_seconds > 0:
            logger.info(
                "waiting_for_spec_reload",
                extra={
                    "correlation_id": correlation_id,
                    "wait_seconds": wait_seconds,
                },
            )
            time.sleep(wait_seconds)
            
            # Update instance host URL
            update_instance_host_url(cfg, app_id, instance_id, entry.host_url, correlation_id)
    else:
        # Create new app
        result = create_app(
            cfg, app_name, spec_file, entry.host_url, output_dir, wait_seconds, correlation_id
        )
        if not result:
            return ProcessingResult(
                app_entry=entry,
                status="failed_create",
                operation="create",
                error_message="Failed to create application",
                spec_file=spec_file,
                app_url="",
            )

        app_id, instance_id = result
        operation = "create"

    # Step 3: Optional scan
    scan_id = ""
    if trigger_scans:
        scan_id_result = trigger_scan(app_id, instance_id, output_dir, correlation_id)
        if not scan_id_result:
            logger.warning(
                "scan_failed_but_continuing",
                extra={
                    "correlation_id": correlation_id,
                    "app_id": app_id,
                },
            )
        else:
            scan_id = scan_id_result

    # Construct URL for successful operations
    app_url = construct_app_url(cfg, app_id, instance_id)
    
    return ProcessingResult(
        app_entry=entry,
        status="success",
        operation=operation,
        spec_file=spec_file,
        app_id=app_id,
        instance_id=instance_id,
        scan_id=scan_id,
        app_url=app_url,
    )


def main() -> None:
    """Main entry point for batch fetch-update-reload workflow.
    
    Why: Orchestrates complete batch processing with proper error handling and reporting.
    """
    setup_logging()
    correlation_id = new_correlation_id()

    args = parse_args()
    
    # Load configuration
    cfg = load_config()

    logger.info(
        "batch_workflow_started",
        extra={
            "correlation_id": correlation_id,
            "mapping_file": args.mapping,
            "env_prefix": args.env_prefix,
            "scan_enabled": args.scan,
            "update_mapping": args.update_mapping,
        },
    )

    # Load mapping file
    mapping_path = Path(args.mapping)
    entries = load_mapping_file(mapping_path, correlation_id)

    if not entries:
        logger.warning(
            "no_entries_found",
            extra={"correlation_id": correlation_id},
        )
        result = BatchResult(
            status="success",
            total_apis=0,
            successful_operations=0,
            failed_operations=0,
        )
        print(json.dumps({"script": SCRIPT, "status": "success", "data": result.__dict__}))
        sys.exit(0)

    # Determine output directory
    output_dir = args.output_dir or os.getenv("APISEC_OUTPUT_DIR", "output")

    # Determine OAuth token URL
    oauth_token_url = args.oauth_token_url or os.getenv("OAUTH_TOKEN_URL")
    
    # Determine spec load wait time
    wait_seconds = args.spec_load_wait if args.spec_load_wait > 0 else int(
        os.getenv("SPEC_LOAD_WAIT_SECONDS", "20")
    )

    # Process each entry
    processing_results: list[ProcessingResult] = []
    for entry in entries:
        proc_result = process_api_entry(
            cfg, entry, args.env_prefix, args.scan, output_dir, oauth_token_url, wait_seconds, correlation_id
        )
        processing_results.append(proc_result)

    # Update mapping file if requested
    mapping_updated = False
    if args.update_mapping:
        mapping_updated = update_mapping_file(mapping_path, entries, processing_results, correlation_id)

    # Generate summary
    successful = sum(1 for r in processing_results if r.status == "success")
    failed = len(processing_results) - successful

    batch_result = BatchResult(
        status="success" if failed == 0 else "partial_success",
        total_apis=len(entries),
        successful_operations=successful,
        failed_operations=failed,
        results=[
            {
                "app_name": r.app_entry.app_name,
                "status": r.status,
                "operation": r.operation,
                "app_id": r.app_id,
                "instance_id": r.instance_id,
                "scan_id": r.scan_id,
                "app_url": r.app_url,
                "host_url": r.app_entry.host_url,
                "error_message": r.error_message,
            }
            for r in processing_results
        ],
        mapping_updated=mapping_updated,
    )

    # Write receipt
    receipt_data = {
        "summary": {
            "total_apis": batch_result.total_apis,
            "successful": batch_result.successful_operations,
            "failed": batch_result.failed_operations,
            "mapping_updated": batch_result.mapping_updated,
        },
        "results": batch_result.results,
    }
    write_receipt(Path(output_dir), SCRIPT, receipt_data)

    logger.info(
        "batch_workflow_completed",
        extra={
            "correlation_id": correlation_id,
            "total": batch_result.total_apis,
            "successful": batch_result.successful_operations,
            "failed": batch_result.failed_operations,
        },
    )

    # Output JSON envelope
    print(
        json.dumps(
            {
                "script": SCRIPT,
                "version": "v1",
                "status": batch_result.status,
                "data": batch_result.__dict__,
            }
        )
    )

    sys.exit(0 if failed == 0 else 1)


if __name__ == "__main__":
    main()

