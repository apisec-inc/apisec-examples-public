#!/usr/bin/env python3
"""Interactive application setup for APIsec NG.

This script provides an interactive flow for either:
- Creating a new application (--app-name)
- Updating an existing application (--app-id)

Usage:
  # Create new app interactively
  uv run python ./scripts/setup_app.py --interactive --app-name "My API" --spec-file openapi.json
  
  # Update existing app interactively  
  uv run python ./scripts/setup_app.py --interactive --app-id "app-123" --spec-file openapi.json

Environment:
  APISEC_API_URL (default https://api.apisecapps.com/v1)
  APISEC_API_TOKEN (Bearer added if missing)
  APISEC_OUTPUT_DIR (default output/)
"""

from __future__ import annotations

import argparse
import json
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
    write_receipt,
)

SCRIPT = "setup_app"
logger = get_logger(__name__)


def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description=SCRIPT)
    p.add_argument("--interactive", action="store_true", help="Run in interactive mode")
    
    # Mutually exclusive: either app-name (new) or app-id (existing)
    g = p.add_mutually_exclusive_group(required=True)
    g.add_argument("--app-name", help="Name for new application")
    g.add_argument("--app-id", help="ID of existing application")
    
    # Spec source (mutually exclusive)
    spec_group = p.add_mutually_exclusive_group(required=True)
    spec_group.add_argument("--spec-file", help="Path to OpenAPI file (json/yaml)")
    spec_group.add_argument("--spec-url", help="URL to OpenAPI spec")
    
    p.add_argument(
        "--auth-from",
        dest="auth_from",
        help="Path to auth JSON for protected URL",
    )
    p.add_argument("--output-dir", default="", help="Output directory (default: output/)")
    p.add_argument("--verbose", action="store_true")
    p.add_argument("--force", action="store_true", help="Bypass output path guard")
    return p.parse_args()


def parse_openapi_spec(spec_path: Path) -> dict[str, Any]:
    """Parse OpenAPI spec and extract server URLs."""
    try:
        with spec_path.open("r", encoding="utf-8") as f:
            if spec_path.suffix.lower() in [".yaml", ".yml"]:
                import yaml
                spec = yaml.safe_load(f)
            else:
                spec = json.load(f)
        
        # Extract server URLs
        servers = spec.get("servers", [])
        host_urls = []
        for server in servers:
            if isinstance(server, dict) and "url" in server:
                host_urls.append(server["url"])
        
        return {
            "spec": spec,
            "host_urls": host_urls,
            "title": spec.get("info", {}).get("title", "Unknown API"),
            "version": spec.get("info", {}).get("version", "Unknown"),
        }
    except Exception as e:
        logger.error("spec_parse_failed", extra={
            "spec_path": str(spec_path),
            "error": str(e),
        })
        err_json(
            SCRIPT,
            code="spec_parse_failed",
            message=f"Failed to parse OpenAPI spec: {spec_path}",
            why=str(e),
            suggestion="Ensure the spec file is valid JSON or YAML",
            exit_code=2,
        )
        raise SystemExit(2) from None


def show_spec_analysis(spec_info: dict[str, Any]) -> None:
    """Display parsed spec information to user."""
    print("\n📋 OpenAPI Spec Analysis:")
    print(f"   Title: {spec_info['title']}")
    print(f"   Version: {spec_info['version']}")
    print(f"   Found {len(spec_info['host_urls'])} server URLs:")
    
    for i, url in enumerate(spec_info['host_urls'], 1):
        print(f"   {i}. {url}")


def interactive_instance_selection(host_urls: list[str]) -> list[str]:
    """Interactive selection of instances to create."""
    if not host_urls:
        print("\n⚠️  No server URLs found in spec")
        return []
    
    print("\n🔧 Instance Selection:")
    print("Select which instances to create (press Enter for all):")
    
    selected = []
    for _i, url in enumerate(host_urls, 1):
        response = input(f"   Create instance for {url}? [Y/n]: ").strip().lower()
        if response in ["", "y", "yes"]:
            selected.append(url)
    
    return selected


def create_application(cfg: EnvConfig, app_name: str, spec_path: Path, correlation_id: str) -> dict[str, Any]:
    """Create a new application from spec file."""
    logger.info("creating_application", extra={
        "correlation_id": correlation_id,
        "app_name": app_name,
        "spec_path": str(spec_path),
    })
    
    url = f"{cfg.apisec_api_url}/applications/oas"
    curl_args = [
        "-sS", "-X", "POST", url,
        "-H", auth_header(cfg.apisec_api_token),
        "-F", f"fileUpload=@{spec_path};type=application/json",
        "-F", f"applicationName={app_name}",
        "-F", "origin=TENANT_PORTAL",
        "-F", "oasUrl=",
    ]
    
    result = curl_json_or_exit(SCRIPT, curl_args)
    app_id = result.get("applicationId") or result.get("application_id")
    
    if not app_id:
        err_json(
            SCRIPT,
            code="create_failed",
            message="Application creation failed",
            why="No applicationId in response",
            suggestion="Check API token and spec file validity",
            exit_code=3,
        )
    
    logger.info("application_created", extra={
        "correlation_id": correlation_id,
        "app_id": app_id,
        "app_name": app_name,
    })
    
    return result


def get_existing_instances(cfg: EnvConfig, app_id: str, correlation_id: str) -> list[dict[str, Any]]:
    """Get existing instances for an application."""
    logger.info("fetching_existing_instances", extra={
        "correlation_id": correlation_id,
        "app_id": app_id,
    })
    
    # This would need to be implemented based on the API
    # For now, return empty list
    return []


def create_instances(cfg: EnvConfig, app_id: str, host_urls: list[str], correlation_id: str) -> list[str]:
    """Create instances for the given host URLs."""
    if not host_urls:
        return []
    
    logger.info("creating_instances", extra={
        "correlation_id": correlation_id,
        "app_id": app_id,
        "host_url_count": len(host_urls),
    })
    
    batch_url = f"{cfg.apisec_api_url}/applications/{app_id}/instances/batch"
    payload = {"instanceRequestItems": [{"hostUrl": url} for url in host_urls]}
    
    curl_args = [
        "-sS", "-X", "POST", batch_url,
        "-H", auth_header(cfg.apisec_api_token),
        "-H", "Content-Type: application/json",
        "-d", json.dumps(payload),
    ]
    
    result = curl_json_or_exit(SCRIPT, curl_args)
    instance_ids = [i.get("instanceId", "") for i in result.get("instances", [])]
    
    logger.info("instances_created", extra={
        "correlation_id": correlation_id,
        "app_id": app_id,
        "instance_ids": instance_ids,
    })
    
    return instance_ids


def main() -> None:
    setup_logging()
    correlation_id = new_correlation_id()
    
    args = parse_args()
    cfg: EnvConfig = load_config()
    
    logger.info("setup_app_started", extra={
        "correlation_id": correlation_id,
        "app_name": args.app_name,
        "app_id": args.app_id,
        "has_spec_file": args.spec_file is not None,
        "has_spec_url": args.spec_url is not None,
        "interactive": args.interactive,
    })
    
    out_dir = ensure_output_dir(args.output_dir or cfg.apisec_output_dir, force=args.force)
    
    # Handle spec file/URL
    if args.spec_file:
        spec_path = Path(args.spec_file)
        if not spec_path.exists():
            err_json(
                SCRIPT,
                code="spec_not_found",
                message=f"Spec file not found: {spec_path}",
                why="Path does not exist",
                suggestion="Provide a valid --spec-file path",
                exit_code=2,
            )
    else:
        # Handle spec URL - would need to fetch it first
        err_json(
            SCRIPT,
            code="not_implemented",
            message="Spec URL handling not yet implemented",
            why="URL fetching requires additional logic",
            suggestion="Use --spec-file for now",
            exit_code=2,
        )
    
    # Parse the spec
    spec_info = parse_openapi_spec(spec_path)
    
    if args.interactive:
        print("\n🚀 APIsec NG Application Setup")
        print(f"   Mode: {'New Application' if args.app_name else 'Update Existing'}")
        if args.app_name:
            print(f"   App Name: {args.app_name}")
        else:
            print(f"   App ID: {args.app_id}")
        
        show_spec_analysis(spec_info)
        
        # Interactive instance selection
        selected_urls: list[str] = interactive_instance_selection(spec_info['host_urls'])
        
        if not selected_urls:
            print("\n❌ No instances selected. Exiting.")
            return
    else:
        # Non-interactive mode - use all URLs
        selected_urls = list(spec_info['host_urls'])
    
    # Create or update application
    if args.app_name:
        # Create new application
        app_result = create_application(cfg, args.app_name, spec_path, correlation_id)
        app_id = app_result.get("applicationId") or app_result.get("application_id")
        if not isinstance(app_id, str) or not app_id:
            err_json(
                SCRIPT,
                code="create_failed",
                message="Application creation failed",
                why="applicationId missing or invalid",
                suggestion="Check API token and spec file validity",
                exit_code=3,
            )
            raise SystemExit(3)
        
        print(f"\n✅ Application created: {app_id}")
        
        # Create instances
        if selected_urls:
            instance_ids = create_instances(cfg, app_id, selected_urls, correlation_id)
            print(f"✅ Created {len(instance_ids)} instances")
    else:
        # Update existing application
        app_id = args.app_id
        
        # Show existing instances
        existing_instances = get_existing_instances(cfg, app_id, correlation_id)
        if existing_instances:
            print("\n📋 Existing instances:")
            for instance in existing_instances:
                print(f"   - {instance.get('hostUrl', 'Unknown')}")
        
        # Ask about instance handling
        if args.interactive and existing_instances:
            response = input("\nAdd to existing instances? [Y/n]: ").strip().lower()
            if response in ["n", "no"]:
                print("❌ Instance update cancelled")
                return
        
        # Create new instances
        if selected_urls:
            instance_ids = create_instances(cfg, app_id, selected_urls, correlation_id)
            print(f"✅ Created {len(instance_ids)} new instances")
    
    # Write receipt
    receipt = {
        "applicationId": app_id,
        "applicationName": args.app_name or "Existing App",
        "createdInstanceIds": instance_ids if 'instance_ids' in locals() else [],
        "selectedUrls": selected_urls,
    }
    write_receipt(out_dir, SCRIPT, receipt)
    
    logger.info("setup_app_completed", extra={
        "correlation_id": correlation_id,
        "app_id": app_id,
        "instance_count": len(instance_ids) if 'instance_ids' in locals() else 0,
    })
    
    ok_json(SCRIPT, receipt)


if __name__ == "__main__":
    main()
