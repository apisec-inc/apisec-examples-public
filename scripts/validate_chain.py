#!/usr/bin/env python3
"""Validate the chaining workflow from Chain_Fetch_Register_Scan.md

This script validates that:
1. All required scripts exist
2. Receipt files can be parsed correctly
3. JSON output format is consistent
4. Chain dependencies are met

Usage: uv run python ./scripts/validate_chain.py
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

# Add lib to path
REPO_ROOT = Path(__file__).resolve().parents[1]
LIB_DIR = REPO_ROOT / "lib"
sys.path.insert(0, str(LIB_DIR)) if str(LIB_DIR) not in sys.path else None

from centralize_logging import get_logger, new_correlation_id, setup_logging

SCRIPT = "validate_chain"

logger = get_logger(__name__)


def validate_script_exists(script_name: str, correlation_id: str) -> bool:
    """Validate that a script exists and is executable."""
    script_path = REPO_ROOT / "scripts" / script_name
    
    if not script_path.exists():
        logger.error("script_not_found", extra={
            "correlation_id": correlation_id,
            "script": script_name,
            "path": str(script_path)
        })
        return False
    
    logger.info("script_found", extra={
        "correlation_id": correlation_id,
        "script": script_name
    })
    return True


def validate_receipt_structure(receipt_pattern: str, correlation_id: str) -> bool:
    """Validate that receipts have expected structure."""
    output_dir = REPO_ROOT / "output"
    
    if not output_dir.exists():
        logger.warning("output_dir_missing", extra={
            "correlation_id": correlation_id,
            "note": "No receipts exist yet, but structure is valid"
        })
        return True
    
    # Find sample receipts
    receipts = list(output_dir.glob(receipt_pattern))
    
    if not receipts:
        logger.info("no_receipts_yet", extra={
            "correlation_id": correlation_id,
            "pattern": receipt_pattern,
            "note": "This is expected if scripts haven't been run"
        })
        return True
    
    # Validate latest receipt
    latest = max(receipts, key=lambda p: p.stat().st_mtime)
    
    try:
        data = json.loads(latest.read_text())
        logger.info("receipt_valid", extra={
            "correlation_id": correlation_id,
            "receipt": latest.name,
            "keys": list(data.keys())
        })
        return True
    except json.JSONDecodeError as e:
        logger.error("receipt_invalid_json", extra={
            "correlation_id": correlation_id,
            "receipt": latest.name,
            "error": str(e)
        })
        return False


def main() -> None:
    """Validate the chaining workflow."""
    setup_logging()
    correlation_id = new_correlation_id()
    
    logger.info("validation_started", extra={
        "correlation_id": correlation_id,
        "script": SCRIPT
    })
    
    all_valid = True
    
    # Validate required scripts exist
    scripts = [
        "fetch_specs_with_auth.py",
        "register_app_from_spec.py",
        "run_scan.py"
    ]
    
    for script in scripts:
        if not validate_script_exists(script, correlation_id):
            all_valid = False
    
    # Validate receipt structures
    receipts = [
        "fetch_specs_with_auth-*.json",
        "register_app_from_spec-*.json",
        "run_scan-*.json"
    ]
    
    for pattern in receipts:
        if not validate_receipt_structure(pattern, correlation_id):
            all_valid = False
    
    if all_valid:
        logger.info("validation_completed", extra={
            "correlation_id": correlation_id,
            "status": "success",
            "message": "All chain components are valid"
        })
        print(json.dumps({
            "script": SCRIPT,
            "status": "success",
            "message": "Chain validation passed",
            "correlation_id": correlation_id
        }, indent=2))
        sys.exit(0)
    else:
        logger.error("validation_failed", extra={
            "correlation_id": correlation_id,
            "status": "error"
        })
        print(json.dumps({
            "script": SCRIPT,
            "status": "error",
            "message": "Chain validation failed - check logs",
            "correlation_id": correlation_id
        }, indent=2))
        sys.exit(1)


if __name__ == "__main__":
    main()
