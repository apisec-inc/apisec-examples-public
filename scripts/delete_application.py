#!/usr/bin/env python3
"""Delete an application by ID (removes application and all instances).

Why: Provides a safe, auditable way to delete applications with confirmation prompts
and comprehensive logging. Useful for cleanup and batch processing workflows.

1 API call: DELETE /v1/applications/{application_id}

Usage:
  # Delete with confirmation prompt
  uv run python ./scripts/delete_application.py \
    --app-id 01999abc-1234-5678-9abc-def012345678

  # Delete without confirmation (dangerous!)
  uv run python ./scripts/delete_application.py \
    --app-id 01999abc-1234-5678-9abc-def012345678 \
    --yes

  # Verify deletion only (dry-run)
  uv run python ./scripts/delete_application.py \
    --app-id 01999abc-1234-5678-9abc-def012345678 \
    --dry-run

Environment:
  APISEC_API_TOKEN ("Bearer " prefix NOT required)
  APISEC_API_URL (DO NOT CHANGE: https://api.apisecapps.com/v1)
  APISEC_OUTPUT_DIR (HIGHLY recommend keep default: output/)
  LOG_LEVEL (DEBUG, INFO, WARNING, ERROR - default: WARNING)
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import Any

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
    run_curl,
    write_receipt,
)

SCRIPT = "delete_application"
logger = get_logger(__name__)


def parse_args() -> argparse.Namespace:
    """Parse command-line arguments.
    
    Why: Provides clear, validated inputs with safety guardrails for deletion operations.
    
    Returns:
        Parsed arguments with app_id, confirmation, and output options
    """
    p = argparse.ArgumentParser(
        description="Delete an application by ID (removes application and all instances)",
        epilog="⚠️  WARNING: This deletes the ENTIRE application and ALL its instances!"
    )
    p.add_argument(
        "--app-id",
        required=True,
        help="Application ID to delete (ULID format: 01999abc...)"
    )
    p.add_argument(
        "--yes",
        action="store_true",
        help="Skip confirmation prompt (dangerous - use with caution!)"
    )
    p.add_argument(
        "--dry-run",
        action="store_true",
        help="Verify application exists without deleting (safe testing)"
    )
    p.add_argument(
        "--output-dir",
        default="",
        help="Output directory for receipt (default: output/)"
    )
    p.add_argument(
        "--verbose",
        action="store_true",
        help="Enable verbose logging (shows HTTP details)"
    )
    p.add_argument(
        "--force",
        action="store_true",
        help="Bypass output path guard (allows writes outside repo)"
    )
    return p.parse_args()


def verify_application_exists(cfg: EnvConfig, app_id: str, correlation_id: str) -> dict[str, Any]:
    """Verify application exists before deletion.
    
    Why: Prevents unnecessary API calls and provides clear error messages
    if the application doesn't exist or is inaccessible.
    
    Args:
        cfg: Environment configuration with API URL and token
        app_id: Application ID to verify
        correlation_id: Request correlation ID for tracing
        
    Returns:
        Application data dictionary if found
        
    Raises:
        SystemExit: If application not found or API call fails
    """
    url = f"{cfg.apisec_api_url}/applications/{app_id}"
    curl_args = [
        "-sS",
        "-X", "GET",
        "-H", auth_header(cfg.apisec_api_token),
        "-H", "Accept: application/json",
        url
    ]
    
    logger.info("verifying_application_exists", extra={
        "correlation_id": correlation_id,
        "app_id": app_id,
    })
    
    try:
        rc, out, err = run_curl(curl_args)
    except ValueError as ex:
        err_json(
            SCRIPT,
            code="invalid_input",
            message="Invalid curl arguments",
            why=str(ex),
            suggestion="Check that app_id is properly formatted (ULID)",
            exit_code=2,
        )
    
    if rc != 0:
        err_json(
            SCRIPT,
            code="verification_failed",
            message="Failed to verify application exists",
            why=err.strip() or "Network or API error",
            suggestion="Check APISEC_API_URL and APISEC_API_TOKEN, verify network connectivity",
            exit_code=3,
        )
    
    import json
    try:
        app_data = json.loads(out or "{}")
        
        # Handle different response formats
        if isinstance(app_data, dict):
            # Check if this is an error response
            if app_data.get("status") == "error" or "error" in app_data:
                error_msg = app_data.get("error", {}).get("message", "Application not found")
                err_json(
                    SCRIPT,
                    code="application_not_found",
                    message="Application does not exist",
                    why=f"API returned: {error_msg}",
                    suggestion=f"Verify app_id '{app_id}' is correct using list_applications",
                    exit_code=4,
                )
            
            # Valid application response
            logger.info("application_verified", extra={
                "correlation_id": correlation_id,
                "app_id": app_id,
                "app_name": app_data.get("name", "unknown")
            })
            return app_data
        else:
            err_json(
                SCRIPT,
                code="invalid_response",
                message="Unexpected API response format",
                why=f"Expected dict, got {type(app_data).__name__}",
                suggestion="This may indicate an API version mismatch",
                exit_code=4,
            )
    except json.JSONDecodeError:
        err_json(
            SCRIPT,
            code="invalid_json",
            message="Server returned non-JSON response",
            why=out[:200] if out else "empty response",
            suggestion="Retry with --verbose to see full response",
            exit_code=4,
        )
    
    # Should never reach here
    raise SystemExit(4)


def delete_application(cfg: EnvConfig, app_id: str, correlation_id: str, verbose: bool) -> dict[str, Any]:
    """Delete application via API.
    
    Why: Executes the actual deletion with proper error handling and
    detailed logging for audit trails.
    
    Args:
        cfg: Environment configuration
        app_id: Application ID to delete
        correlation_id: Request correlation ID for tracing
        verbose: Whether to show verbose output
        
    Returns:
        Dictionary with deletion result and timestamp
    """
    url = f"{cfg.apisec_api_url}/applications/{app_id}"
    curl_args = [
        "-sS",
        "-X", "DELETE",
        "-H", auth_header(cfg.apisec_api_token),
        "-H", "Accept: application/json",
        url
    ]
    
    logger.info("deleting_application", extra={
        "correlation_id": correlation_id,
        "app_id": app_id,
    })
    
    # Execute deletion
    result = curl_json_or_exit(SCRIPT, curl_args, verbose=verbose)
    
    logger.info("application_deleted", extra={
        "correlation_id": correlation_id,
        "app_id": app_id,
        "result": "success"
    })
    
    return {
        "app_id": app_id,
        "deleted": True,
        "timestamp": result.get("timestamp", "unknown")
    }


def prompt_confirmation(app_id: str, app_data: dict[str, Any]) -> bool:
    """Prompt user for deletion confirmation.
    
    Why: Provides a safety check before destructive operations,
    clearly displaying what will be deleted.
    
    Args:
        app_id: Application ID to delete
        app_data: Application information for display
        
    Returns:
        True if user confirms, False otherwise
    """
    app_name = app_data.get("name", "unknown")
    
    print("\n" + "="*70, file=sys.stderr)
    print("⚠️  WARNING: DESTRUCTIVE OPERATION", file=sys.stderr)
    print("="*70, file=sys.stderr)
    print("\nYou are about to DELETE:", file=sys.stderr)
    print(f"  Application ID:   {app_id}", file=sys.stderr)
    print(f"  Application Name: {app_name}", file=sys.stderr)
    print("\nThis will:", file=sys.stderr)
    print("  • Delete the entire application", file=sys.stderr)
    print("  • Delete ALL instances associated with this application", file=sys.stderr)
    print("  • Remove ALL scan results and detections", file=sys.stderr)
    print("  • Cannot be undone!", file=sys.stderr)
    print("\n" + "="*70 + "\n", file=sys.stderr)
    
    try:
        response = input(f"Type 'DELETE {app_id}' to confirm: ").strip()
        return response == f"DELETE {app_id}"
    except (KeyboardInterrupt, EOFError):
        print("\n\nOperation cancelled by user", file=sys.stderr)
        return False


def main() -> None:
    """Main entry point for delete_application script.
    
    Why: Orchestrates the deletion workflow with proper safety checks,
    logging, and receipt generation for audit trails.
    """
    setup_logging()
    correlation_id = new_correlation_id()
    
    args = parse_args()
    cfg: EnvConfig = load_config()
    
    logger.info("delete_application_started", extra={
        "correlation_id": correlation_id,
        "app_id": args.app_id,
        "dry_run": args.dry_run,
        "skip_confirmation": args.yes,
    })
    
    out_dir = ensure_output_dir(args.output_dir or cfg.apisec_output_dir, force=args.force)
    
    # Step 1: Verify application exists
    app_data = verify_application_exists(cfg, args.app_id, correlation_id)
    app_name = app_data.get("name", "unknown")
    
    # Step 2: Dry-run mode - verify only
    if args.dry_run:
        logger.info("dry_run_verification_complete", extra={
            "correlation_id": correlation_id,
            "app_id": args.app_id,
            "app_name": app_name,
        })
        ok_json(SCRIPT, {
            "dry_run": True,
            "app_id": args.app_id,
            "app_name": app_name,
            "exists": True,
            "message": "Application exists and can be deleted (dry-run, no changes made)"
        })
        return
    
    # Step 3: Confirmation prompt (unless --yes)
    if not args.yes:
        if not prompt_confirmation(args.app_id, app_data):
            logger.info("deletion_cancelled", extra={
                "correlation_id": correlation_id,
                "app_id": args.app_id,
                "reason": "user_cancelled"
            })
            ok_json(SCRIPT, {
                "cancelled": True,
                "app_id": args.app_id,
                "app_name": app_name,
                "message": "Deletion cancelled by user"
            })
            return
    
    # Step 4: Execute deletion
    result = delete_application(cfg, args.app_id, correlation_id, args.verbose)
    
    # Step 5: Write receipt
    receipt = {
        "app_id": args.app_id,
        "app_name": app_name,
        "deleted": True,
        "correlation_id": correlation_id,
        **result
    }
    
    receipt_path = write_receipt(out_dir, SCRIPT, receipt)
    
    logger.info("delete_application_completed", extra={
        "correlation_id": correlation_id,
        "app_id": args.app_id,
        "receipt": str(receipt_path)
    })
    
    # Step 6: Output success
    ok_json(SCRIPT, {
        "app_id": args.app_id,
        "app_name": app_name,
        "deleted": True,
        "receipt_file": str(receipt_path),
        "message": f"Successfully deleted application '{app_name}' ({args.app_id})"
    })


if __name__ == "__main__":
    main()

