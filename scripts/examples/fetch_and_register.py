#!/usr/bin/env python3
"""Example: Fetch protected spec and register as application (Python version).

Why: Demonstrates complete workflow for onboarding authenticated APIs using Python
instead of shell scripting, showing proper error handling and JSON parsing patterns.

Usage:
  # With environment variables
  export PROTECTED_API_URL="https://protected.example.com/openapi.json"
  export APP_NAME="Protected Example API"
  
  uv run python ./scripts/examples/fetch_and_register.py

  # Or with command-line arguments
  uv run python ./scripts/examples/fetch_and_register.py \
    --url "https://api.example.com/openapi.json" \
    --app-name "My API" \
    --auth-from ./config/auth.json

Prerequisites:
  - APISEC_API_TOKEN environment variable set
  - Auth configuration file (default: ./config/auth.json)
  - Python 3.9+

Based on: Chaining_Recipes.md Recipe 1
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

SCRIPT = "fetch_and_register"
logger = get_logger(__name__)


@dataclass
class WorkflowResult:
    """Result of fetch and register workflow.
    
    Why: Provides structured output for programmatic use and chaining
    with other workflows.
    """
    status: str
    app_name: str
    app_id: str | None
    spec_file: str | None
    instance_count: int
    first_instance_id: str | None
    error: str | None = None


def parse_args() -> argparse.Namespace:
    """Parse command-line arguments.
    
    Why: Allows flexible configuration via CLI or environment variables.
    
    Returns:
        Parsed arguments with URL, app name, and auth config
    """
    p = argparse.ArgumentParser(
        description="Fetch protected spec and register as application",
        epilog="Example: uv run python scripts/examples/fetch_and_register.py "
               "--url https://api.example.com/openapi.json --app-name 'My API'"
    )
    p.add_argument(
        "--url",
        dest="api_url",
        help="Protected API OpenAPI spec URL (or set PROTECTED_API_URL env var)"
    )
    p.add_argument(
        "--app-name",
        help="Application name for registration (or set APP_NAME env var)"
    )
    p.add_argument(
        "--auth-from",
        default="./config/auth.json",
        help="Path to auth config file (default: ./config/auth.json)"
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
    return p.parse_args()


def validate_prerequisites(args: argparse.Namespace, correlation_id: str) -> tuple[str, str, Path]:
    """Validate prerequisites and environment.
    
    Why: Fail fast with clear error messages if prerequisites are missing,
    rather than failing deep in the workflow.
    
    Args:
        args: Parsed command-line arguments
        correlation_id: Request correlation ID for tracing
        
    Returns:
        Tuple of (api_url, app_name, auth_config_path)
        
    Raises:
        SystemExit: If any prerequisite is missing
    """
    logger.info("validating_prerequisites", extra={
        "correlation_id": correlation_id
    })
    
    # Get URL from args or environment
    api_url = args.api_url or os.getenv("PROTECTED_API_URL", "")
    if not api_url:
        logger.error("missing_api_url", extra={
            "correlation_id": correlation_id
        })
        print("❌ Error: PROTECTED_API_URL not set", file=sys.stderr)
        print("Usage: Set PROTECTED_API_URL env var or use --url flag", file=sys.stderr)
        sys.exit(1)
    
    # Get app name from args or environment
    app_name = args.app_name or os.getenv("APP_NAME", "")
    if not app_name:
        logger.error("missing_app_name", extra={
            "correlation_id": correlation_id
        })
        print("❌ Error: APP_NAME not set", file=sys.stderr)
        print("Usage: Set APP_NAME env var or use --app-name flag", file=sys.stderr)
        sys.exit(1)
    
    # Check auth config file exists
    auth_config = Path(args.auth_from)
    if not auth_config.exists():
        logger.error("auth_config_not_found", extra={
            "correlation_id": correlation_id,
            "path": str(auth_config)
        })
        print(f"❌ Error: Auth config not found: {auth_config}", file=sys.stderr)
        print("Create from template:", file=sys.stderr)
        print("  cp config/auth-examples/api_key.example.auth.json config/auth.json", file=sys.stderr)
        sys.exit(1)
    
    # Check APISEC_API_TOKEN
    if not os.getenv("APISEC_API_TOKEN"):
        logger.error("missing_api_token", extra={
            "correlation_id": correlation_id
        })
        print("❌ Error: APISEC_API_TOKEN not set", file=sys.stderr)
        sys.exit(1)
    
    logger.info("prerequisites_validated", extra={
        "correlation_id": correlation_id,
        "api_url": api_url,
        "app_name": app_name,
        "auth_config": str(auth_config)
    })
    
    return api_url, app_name, auth_config


def run_script(script_path: Path, script_args: list[str], correlation_id: str) -> dict[str, Any]:
    """Run a Python script and return its JSON output.
    
    Why: Provides consistent error handling and logging for script execution,
    making it easy to chain multiple scripts together.
    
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
        "arg_count": len(script_args)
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
            sys.exit(result.returncode)
        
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
            print(f"❌ {script_path.name} error: {error_info.get('message', 'Unknown error')}", file=sys.stderr)
            sys.exit(1)
        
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
        print(f"❌ {script_path.name} returned invalid JSON", file=sys.stderr)
        print(result.stdout[:200], file=sys.stderr)
        sys.exit(1)
    except Exception as e:
        logger.error("unexpected_error", extra={
            "correlation_id": correlation_id,
            "script": script_path.name,
            "error": str(e)
        })
        print(f"❌ Unexpected error: {e}", file=sys.stderr)
        sys.exit(1)


def main() -> None:
    """Main entry point for fetch and register workflow.
    
    Why: Orchestrates the complete workflow with proper error handling,
    logging, and user feedback at each step.
    """
    setup_logging()
    correlation_id = new_correlation_id()
    
    args = parse_args()
    
    logger.info("fetch_and_register_started", extra={
        "correlation_id": correlation_id
    })
    
    print("\n" + "=" * 60)
    print("  Fetch Protected Spec → Register Application")
    print("=" * 60 + "\n")
    
    # Step 0: Validate prerequisites
    api_url, app_name, auth_config = validate_prerequisites(args, correlation_id)
    print("✅ Prerequisites validated\n")
    
    # Step 1: Fetch protected spec
    print(f"→ Step 1: Fetching protected OpenAPI spec...")
    print(f"  URL: {api_url}")
    print(f"  Auth: {auth_config}")
    
    fetch_script = SCRIPTS_DIR / "fetch_spec.py"
    fetch_args = [
        "--url", api_url,
        "--auth-from", str(auth_config),
        "--output-dir", args.output_dir
    ]
    if args.verbose:
        fetch_args.append("--verbose")
    
    fetch_result = run_script(fetch_script, fetch_args, correlation_id)
    spec_file = fetch_result["data"]["output_file"]
    
    print(f"✅ Fetched spec: {spec_file}\n")
    
    # Step 2: Register application
    print(f"→ Step 2: Registering application in APIsec...")
    print(f"  App Name: {app_name}")
    print(f"  Spec File: {spec_file}")
    
    register_script = SCRIPTS_DIR / "register_app_from_spec.py"
    register_args = [
        "--app-name", app_name,
        "--spec-file", spec_file,
        "--output-dir", args.output_dir
    ]
    if args.verbose:
        register_args.append("--verbose")
    
    register_result = run_script(register_script, register_args, correlation_id)
    
    app_id = register_result["data"]["applicationId"]
    instance_ids = register_result["data"]["instanceIds"]
    first_instance = instance_ids[0] if instance_ids else None
    instance_count = len(instance_ids)
    
    print(f"✅ Registered application: {app_id}")
    print(f"✅ Created {instance_count} instance(s)\n")
    
    # Step 3: Output summary
    print("=" * 60)
    print("  Summary")
    print("=" * 60 + "\n")
    print(f"Application Name:  {app_name}")
    print(f"Application ID:    {app_id}")
    print(f"Spec File:         {spec_file}")
    print(f"Instance Count:    {instance_count}")
    if first_instance:
        print(f"First Instance ID: {first_instance}")
    print("\nNext Steps:")
    print("  • Run scan:")
    print(f"      uv run python ./scripts/run_scan.py \\")
    print(f"        --app-id {app_id} \\")
    if first_instance:
        print(f"        --instance-id {first_instance}")
    print("\n  • List all instances:")
    print(f"      uv run python ./scripts/list_instances.py \\")
    print(f"        --app-id {app_id}")
    print("\n  • Delete application:")
    print(f"      uv run python ./scripts/delete_application.py \\")
    print(f"        --app-id {app_id}\n")
    
    # Write receipt for audit trail
    receipt = {
        "workflow": "fetch_and_register",
        "app_name": app_name,
        "app_id": app_id,
        "spec_file": spec_file,
        "instance_count": instance_count,
        "first_instance_id": first_instance,
        "api_url": api_url,
        "auth_config": str(auth_config),
        "correlation_id": correlation_id,
    }
    
    # Determine output directory (use default since this is an example)
    from pathlib import Path
    output_dir = Path(args.output_dir)
    output_dir.mkdir(exist_ok=True)
    write_receipt(output_dir, SCRIPT, receipt)
    
    # Output machine-readable result
    result = WorkflowResult(
        status="success",
        app_name=app_name,
        app_id=app_id,
        spec_file=spec_file,
        instance_count=instance_count,
        first_instance_id=first_instance
    )
    
    logger.info("fetch_and_register_completed", extra={
        "correlation_id": correlation_id,
        "app_id": app_id,
        "instance_count": instance_count
    })
    
    # Output JSON
    output = {
        "script": SCRIPT,
        "version": "v1",
        "status": "success",
        "correlation_id": correlation_id,
        "data": {
            "workflow": "fetch_and_register",
            "app_name": app_name,
            "app_id": app_id,
            "spec_file": spec_file,
            "instance_count": instance_count,
            "first_instance_id": first_instance
        }
    }
    
    print(json.dumps(output, indent=2))


if __name__ == "__main__":
    main()

