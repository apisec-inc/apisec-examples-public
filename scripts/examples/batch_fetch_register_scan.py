#!/usr/bin/env python3
"""Example: Batch fetch → register → scan workflow (Python version).

Why: Demonstrates complete batch automation workflow for onboarding multiple
authenticated APIs using Python instead of shell scripting, with proper error
handling, JSON parsing, and receipt-based chaining.

Usage:
  # With importAPI.json config file (uses default output dir)
  uv run python ./scripts/examples/batch_fetch_register_scan.py \
    --config config/importAPI.json

  # With custom output directory
  uv run python ./scripts/examples/batch_fetch_register_scan.py \
    --config config/importAPI.json \
    --output-dir ./my_output

  # With verbose logging
  uv run python ./scripts/examples/batch_fetch_register_scan.py \
    --config config/importAPI.json \
    --verbose

  # With OAuth token URL for Microsoft Azure
  export OAUTH_TOKEN_URL="https://login.microsoftonline.com/your-tenant-guid/oauth2/v2.0/token"
  uv run python ./scripts/examples/batch_fetch_register_scan.py \
    --config config/importAPI.json

  # Or pass OAuth token URL directly
  uv run python ./scripts/examples/batch_fetch_register_scan.py \
    --config config/importAPI.json \
    --oauth-token-url "https://login.microsoftonline.com/your-tenant-guid/oauth2/v2.0/token"

Prerequisites:
  - APISEC_API_TOKEN environment variable set
  - importAPI.json config file with API endpoints and auth
  - Python 3.11.11

Based on: Chain_Fetch_Register_Scan.md batch automation
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any

# Add lib and scripts to path
LIB_DIR = Path(__file__).resolve().parents[2] / "lib"
SCRIPTS_DIR = Path(__file__).resolve().parents[1]
for dir_path in [LIB_DIR, SCRIPTS_DIR]:
    if str(dir_path) not in sys.path:
        sys.path.insert(0, str(dir_path))

from centralize_logging import get_logger, new_correlation_id, setup_logging
from common import write_receipt

SCRIPT = "batch_fetch_register_scan"
logger = get_logger(__name__)


@dataclass
class BatchResult:
    """Result of batch fetch → register → scan workflow.
    
    Why: Provides structured output for programmatic use and audit trails.
    """
    status: str
    total_apis: int
    successful_fetches: int
    successful_registrations: int
    successful_scans: int
    failed_apis: list[dict[str, Any]]
    applications: list[dict[str, Any]]


def parse_args() -> argparse.Namespace:
    """Parse command-line arguments.
    
    Why: Allows flexible configuration via CLI with sensible defaults.
    
    Returns:
        Parsed arguments with config file and options
    """
    p = argparse.ArgumentParser(
        description="Batch fetch → register → scan workflow for multiple APIs",
        epilog="Example: uv run python scripts/examples/batch_fetch_register_scan.py "
               "--config config/importAPI.json"
    )
    p.add_argument(
        "--config",
        required=True,
        help="Path to importAPI.json config file"
    )
    p.add_argument(
        "--output-dir",
        default="output",
        help="Output directory for specs and receipts (default: output/)"
    )
    p.add_argument(
        "--verbose",
        action="store_true",
        help="Enable verbose logging"
    )
    p.add_argument(
        "--dry-run",
        action="store_true",
        help="Show what would be done without executing"
    )
    p.add_argument(
        "--oauth-token-url",
        help="OAuth 2.0 token endpoint URL (for OAuth entries in config)"
    )
    return p.parse_args()


def validate_prerequisites(args: argparse.Namespace, correlation_id: str) -> dict[str, Any]:
    """Validate prerequisites and load config.
    
    Why: Fail fast with clear error messages if prerequisites are missing.
    
    Args:
        args: Parsed command-line arguments
        correlation_id: Request correlation ID for tracing
        
    Returns:
        Loaded config data
        
    Raises:
        SystemExit: If any prerequisite is missing
    """
    logger.info("validating_prerequisites", extra={
        "correlation_id": correlation_id
    })
    
    # Check APISEC_API_TOKEN
    if not os.getenv("APISEC_API_TOKEN"):
        logger.error("missing_api_token", extra={
            "correlation_id": correlation_id
        })
        print("❌ Error: APISEC_API_TOKEN not set", file=sys.stderr)
        sys.exit(1)
    
    # Check config file exists
    config_path = Path(args.config)
    if not config_path.exists():
        logger.error("config_file_not_found", extra={
            "correlation_id": correlation_id,
            "path": str(config_path)
        })
        print(f"❌ Error: Config file not found: {config_path}", file=sys.stderr)
        print("Create from template:", file=sys.stderr)
        print("  cp config/example.importAPI.json config/importAPI.json", file=sys.stderr)
        sys.exit(1)
    
    # Load and validate config
    try:
        with open(config_path, 'r') as f:
            config = json.load(f)
    except json.JSONDecodeError as e:
        logger.error("invalid_config_json", extra={
            "correlation_id": correlation_id,
            "error": str(e)
        })
        print(f"❌ Error: Invalid JSON in config file: {e}", file=sys.stderr)
        sys.exit(1)
    
    # Validate config structure
    if "api" not in config or not isinstance(config["api"], list):
        logger.error("invalid_config_structure", extra={
            "correlation_id": correlation_id
        })
        print("❌ Error: Config must contain 'api' array", file=sys.stderr)
        sys.exit(1)
    
    if not config["api"]:
        logger.error("empty_config", extra={
            "correlation_id": correlation_id
        })
        print("❌ Error: No APIs configured in config file", file=sys.stderr)
        sys.exit(1)
    
    logger.info("prerequisites_validated", extra={
        "correlation_id": correlation_id,
        "config_file": str(config_path),
        "api_count": len(config["api"])
    })
    
    return config


def run_script(script_path: Path, script_args: list[str], correlation_id: str) -> dict[str, Any]:
    """Run a Python script and return its JSON output.
    
    Why: Provides consistent error handling and logging for script execution.
    
    Args:
        script_path: Path to script to execute
        script_args: Arguments to pass to script
        correlation_id: Request correlation ID for tracing
        
    Returns:
        Parsed JSON output from script
        
    Raises:
        SystemExit: If script execution fails
    """
    cmd = ["uv", "run", "python", str(script_path), *script_args]
    
    logger.debug("executing_script", extra={
        "correlation_id": correlation_id,
        "script": script_path.name,
        "script_args": script_args
    })
    
    try:
        result = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            check=False
        )
        
        if result.returncode != 0:
            logger.error("script_execution_failed", extra={
                "correlation_id": correlation_id,
                "script": script_path.name,
                "exit_code": result.returncode,
                "stderr": result.stderr[:200]
            })
            print(f"❌ {script_path.name} failed", file=sys.stderr)
            if result.stderr:
                print(result.stderr, file=sys.stderr)
            raise RuntimeError(f"{script_path.name} failed with exit code {result.returncode}")
        
        # Parse JSON output
        output = json.loads(result.stdout)
        
        # Check status
        if output.get("status") != "success":
            error_info = output.get("error", {})
            logger.error("script_returned_error", extra={
                "correlation_id": correlation_id,
                "script": script_path.name,
                "error_code": error_info.get("code"),
                "error_message": error_info.get("message")
            })
            raise RuntimeError(f"{script_path.name} error: {error_info.get('message', 'Unknown error')}")
        
        logger.info("script_completed", extra={
            "correlation_id": correlation_id,
            "script": script_path.name,
            "status": "success"
        })
        
        return output
        
    except json.JSONDecodeError as e:
        logger.error("invalid_script_output", extra={
            "correlation_id": correlation_id,
            "script": script_path.name,
            "error": str(e)
        })
        raise RuntimeError(f"{script_path.name} returned invalid JSON: {e}")
    except Exception as e:
        logger.error("unexpected_error", extra={
            "correlation_id": correlation_id,
            "script": script_path.name,
            "error": str(e)
        })
        raise


def process_single_api(api_config: dict[str, Any], output_dir: str, verbose: bool, 
                      correlation_id: str) -> dict[str, Any]:
    """Process a single API through fetch → register → scan workflow.
    
    Why: Encapsulates the complete workflow for a single API with proper
    error handling and logging.
    
    Args:
        api_config: Single API configuration from importAPI.json
        output_dir: Output directory for files and receipts
        verbose: Enable verbose logging
        correlation_id: Request correlation ID for tracing
        
    Returns:
        Result dictionary with success/failure status and details
    """
    api_name = api_config.get("name", "Unknown API")
    api_url = api_config.get("apiURL", "")
    
    logger.info("processing_api", extra={
        "correlation_id": correlation_id,
        "api_name": api_name,
        "api_url": api_url
    })
    
    result = {
        "api_name": api_name,
        "api_url": api_url,
        "status": "failed",
        "error": None,
        "app_id": None,
        "instance_ids": [],
        "scan_ids": []
    }
    
    try:
        # Step 1: Fetch spec
        print(f"  → Fetching spec from {api_url}")
        fetch_script = SCRIPTS_DIR / "fetch_spec.py"
        fetch_args = [
            "--url", api_url,
            "--output-dir", output_dir
        ]
        if verbose:
            fetch_args.append("--verbose")
        
        # Add auth if present
        if "authType" in api_config:
            auth_config = {
                "type": api_config["authType"],
                **{k: v for k, v in api_config.items() if k.startswith(("x-", "X-"))}
            }
            # Write temporary auth config
            auth_file = Path(output_dir) / f"temp_auth_{api_name.replace(' ', '_')}.json"
            auth_file.parent.mkdir(exist_ok=True)
            with open(auth_file, 'w') as f:
                json.dump(auth_config, f)
            fetch_args.extend(["--auth-from", str(auth_file)])
        
        fetch_result = run_script(fetch_script, fetch_args, correlation_id)
        spec_file = fetch_result["data"]["output_file"]
        print(f"  ✅ Fetched: {spec_file}")
        
        # Step 2: Register application
        print(f"  → Registering application: {api_name}")
        register_script = SCRIPTS_DIR / "register_app_from_spec.py"
        register_args = [
            "--app-name", api_name,
            "--spec-file", spec_file,
            "--output-dir", output_dir
        ]
        if verbose:
            register_args.append("--verbose")
        
        register_result = run_script(register_script, register_args, correlation_id)
        app_id = register_result["data"]["applicationId"]
        instance_ids = register_result["data"]["instanceIds"]
        result["app_id"] = app_id
        result["instance_ids"] = instance_ids
        print(f"  ✅ Registered: {app_id} ({len(instance_ids)} instances)")
        
        # Step 3: Run scans for each instance
        scan_script = SCRIPTS_DIR / "run_scan.py"
        for instance_id in instance_ids:
            print(f"  → Running scan for instance: {instance_id}")
            scan_args = [
                "--app-id", app_id,
                "--instance-id", instance_id,
                "--output-dir", output_dir
            ]
            if verbose:
                scan_args.append("--verbose")
            
            scan_result = run_script(scan_script, scan_args, correlation_id)
            scan_id = scan_result["data"].get("scanId")
            if scan_id:
                result["scan_ids"].append(scan_id)
            print(f"  ✅ Scan started: {scan_id}")
        
        result["status"] = "success"
        print(f"  ✅ Completed: {api_name}")
        
    except Exception as e:
        result["error"] = str(e)
        print(f"  ❌ Failed: {api_name} - {e}")
        logger.error("api_processing_failed", extra={
            "correlation_id": correlation_id,
            "api_name": api_name,
            "error": str(e)
        })
    
    return result


def main() -> None:
    """Main entry point for batch fetch → register → scan workflow.
    
    Why: Orchestrates the complete batch workflow with proper error handling,
    logging, and user feedback at each step.
    """
    setup_logging()
    correlation_id = new_correlation_id()
    
    args = parse_args()
    
    logger.info("batch_workflow_started", extra={
        "correlation_id": correlation_id
    })
    
    print("\n" + "=" * 70)
    print("  Batch Fetch → Register → Scan Workflow")
    print("=" * 70 + "\n")
    
    # Step 0: Validate prerequisites
    config = validate_prerequisites(args, correlation_id)
    api_list = config["api"]
    total_apis = len(api_list)
    
    print(f"✅ Loaded config: {args.config}")
    print(f"✅ Found {total_apis} API(s) to process\n")
    
    if args.dry_run:
        print("🔍 DRY RUN - Would process the following APIs:")
        for i, api in enumerate(api_list, 1):
            print(f"  {i}. {api.get('name', 'Unknown')} - {api.get('apiURL', 'No URL')}")
        print("\nRun without --dry-run to execute the workflow.")
        return
    
    # Step 1: Batch fetch all specs
    print("→ Step 1: Batch fetching all OpenAPI specs...")
    fetch_script = SCRIPTS_DIR / "fetch_specs_with_auth.py"
    fetch_args = [
        "--config", args.config,
        "--output-dir", args.output_dir
    ]
    if args.verbose:
        fetch_args.append("--verbose")
    if args.oauth_token_url:
        fetch_args.extend(["--oauth-token-url", args.oauth_token_url])
    
    try:
        fetch_result = run_script(fetch_script, fetch_args, correlation_id)
        fetched_specs = fetch_result["data"]["fetched_specs"]
        successful_fetches = fetch_result["data"]["successes"]
        failed_fetches = fetch_result["data"]["failures"]
        
        print(f"✅ Batch fetch completed: {successful_fetches} success, {failed_fetches} failed")
        print(f"✅ Fetched {len(fetched_specs)} spec(s)\n")
        
    except Exception as e:
        print(f"❌ Batch fetch failed: {e}")
        sys.exit(1)
    
    # Step 2: Process each successfully fetched spec
    print("→ Step 2: Registering applications and running scans...")
    
    applications = []
    failed_apis = []
    successful_registrations = 0
    successful_scans = 0
    
    for i, spec_info in enumerate(fetched_specs, 1):
        spec_name = spec_info["name"]
        spec_file = spec_info["output_file"]
        
        print(f"\n[{i}/{len(fetched_specs)}] Processing: {spec_name}")
        
        try:
            # Register application
            print(f"  → Registering application: {spec_name}")
            register_script = SCRIPTS_DIR / "register_app_from_spec.py"
            register_args = [
                "--app-name", spec_name,
                "--spec-file", spec_file,
                "--output-dir", args.output_dir
            ]
            if args.verbose:
                register_args.append("--verbose")
            
            register_result = run_script(register_script, register_args, correlation_id)
            app_id = register_result["data"]["applicationId"]
            instance_ids = register_result["data"]["instanceIds"]
            successful_registrations += 1
            
            print(f"  ✅ Registered: {app_id} ({len(instance_ids)} instances)")
            
            # Run scans for each instance
            scan_script = SCRIPTS_DIR / "run_scan.py"
            scan_ids = []
            for instance_id in instance_ids:
                print(f"  → Running scan for instance: {instance_id}")
                scan_args = [
                    "--app-id", app_id,
                    "--instance-id", instance_id,
                    "--output-dir", args.output_dir
                ]
                if args.verbose:
                    scan_args.append("--verbose")
                
                scan_result = run_script(scan_script, scan_args, correlation_id)
                scan_id = scan_result["data"].get("scanId")
                if scan_id:
                    scan_ids.append(scan_id)
                    successful_scans += 1
                print(f"  ✅ Scan started: {scan_id}")
            
            applications.append({
                "name": spec_name,
                "app_id": app_id,
                "instance_ids": instance_ids,
                "scan_ids": scan_ids,
                "spec_file": spec_file
            })
            
        except Exception as e:
            print(f"  ❌ Failed: {spec_name} - {e}")
            failed_apis.append({
                "name": spec_name,
                "spec_file": spec_file,
                "error": str(e)
            })
            logger.error("api_processing_failed", extra={
                "correlation_id": correlation_id,
                "api_name": spec_name,
                "error": str(e)
            })
    
    # Step 3: Output summary
    print("\n" + "=" * 70)
    print("  Batch Workflow Summary")
    print("=" * 70 + "\n")
    
    print(f"Total APIs:           {total_apis}")
    print(f"Successful Fetches:   {successful_fetches}")
    print(f"Successful Registers: {successful_registrations}")
    print(f"Successful Scans:     {successful_scans}")
    print(f"Failed APIs:          {len(failed_apis)}")
    
    if applications:
        print(f"\n✅ Successfully Processed Applications:")
        for app in applications:
            print(f"  • {app['name']} (ID: {app['app_id']})")
            print(f"    Instances: {len(app['instance_ids'])}")
            print(f"    Scans: {len(app['scan_ids'])}")
    
    if failed_apis:
        print(f"\n❌ Failed APIs:")
        for api in failed_apis:
            print(f"  • {api['name']}: {api['error']}")
    
    # Write receipt for audit trail
    receipt = {
        "workflow": "batch_fetch_register_scan",
        "total_apis": total_apis,
        "successful_fetches": successful_fetches,
        "successful_registrations": successful_registrations,
        "successful_scans": successful_scans,
        "failed_apis": failed_apis,
        "applications": applications,
        "config_file": args.config,
        "correlation_id": correlation_id,
    }
    
    output_dir = Path(args.output_dir)
    output_dir.mkdir(exist_ok=True)
    write_receipt(output_dir, SCRIPT, receipt)
    
    # Output machine-readable result
    result = BatchResult(
        status="success" if not failed_apis else "partial_success",
        total_apis=total_apis,
        successful_fetches=successful_fetches,
        successful_registrations=successful_registrations,
        successful_scans=successful_scans,
        failed_apis=failed_apis,
        applications=applications
    )
    
    logger.info("batch_workflow_completed", extra={
        "correlation_id": correlation_id,
        "total_apis": total_apis,
        "successful_registrations": successful_registrations,
        "successful_scans": successful_scans
    })
    
    # Output JSON
    output = {
        "script": SCRIPT,
        "version": "v1",
        "status": result.status,
        "correlation_id": correlation_id,
        "data": {
            "workflow": "batch_fetch_register_scan",
            "total_apis": result.total_apis,
            "successful_fetches": result.successful_fetches,
            "successful_registrations": result.successful_registrations,
            "successful_scans": result.successful_scans,
            "failed_apis": result.failed_apis,
            "applications": result.applications
        }
    }
    
    print(f"\n📄 Receipt saved: {output_dir / f'{SCRIPT}-*.json'}")
    print("\n" + "=" * 70)
    print(json.dumps(output, indent=2))


if __name__ == "__main__":
    main()
