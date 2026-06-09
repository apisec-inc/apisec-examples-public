#!/usr/bin/env python3
"""Standalone script to fetch APIsec NG applications and instances.

Why: Provides a portable, zero-dependency script that can be dropped into any
Python environment using only uv, using only environment variables for auth,
stdlib + system tools (curl, jq).

Requirements:

    - uv (for package management)
    - Python 3.11+ (stdlib only)
    - curl (system command)
    - jq (optional, for filtering)
    - Environment variable: APISEC_API_TOKEN

Usage:
    # Human-readable table (default)
    uv run python scripts/get_apps_instances.py

    # JSON output to stdout (for piping)
    uv run python scripts/get_apps_instances.py --format json

    # Get all apps with pagination
    uv run python scripts/get_apps_instances.py --get-all --format json

    # Save to JSON file
    uv run python scripts/get_apps_instances.py --get-all --output apps.json

    # Pipe to jq for filtering
    uv run python scripts/get_apps_instances.py --format json | \
        jq '.[] | select(.app_name | contains("Test"))'

Environment Variables:
    APISEC_API_TOKEN: Required. API token for authentication (tenant-scoped)
    APISEC_BASE_URL: Optional. API base URL (default: https://cloud.apisec.ai)
"""

from __future__ import annotations

import argparse
import json
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any

# Add lib to path
LIB_DIR = Path(__file__).resolve().parents[1] / "lib"
if str(LIB_DIR) not in sys.path:
    sys.path.insert(0, str(LIB_DIR))

from centralize_logging import get_logger, new_correlation_id, setup_logging
from common import EnvConfig, auth_header, load_config, write_receipt

# Script metadata
SCRIPT = "get_apps_instances"
__version__ = "1.0.0"
__author__ = "APIsec NG Toolkit"

logger = get_logger(__name__)

# API Configuration
DEFAULT_PAGE_SIZE = 50
DEFAULT_MAX_PAGES = 50


@dataclass
class Instance:
    """Application instance information."""

    instance_id: str
    host_url: str
    updated_at: str | None = None


@dataclass
class Application:
    """Application information."""

    app_id: str
    app_name: str
    app_type: str
    updated_at: str
    instances: list[Instance]


def make_request(cfg: EnvConfig, url: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
    """Make HTTP request using common.py curl wrapper.

    Why: Uses common curl implementation from lib/common.py for consistency.
    Matches NG Client headers: Authorization, Accept, Content-Type.
    """
    # Build URL with query parameters
    if params:
        query_parts = [f"{k}={v}" for k, v in params.items()]
        full_url = f"{url}?{'&'.join(query_parts)}"
    else:
        full_url = url

    # Build curl arguments matching NG Client headers
    curl_args = [
        "-sS",
        "-X",
        "GET",
        full_url,
        "-H",
        auth_header(cfg.apisec_api_token),
        "-H",
        "Accept: application/json",
        "-H",
        "Content-Type: application/json",
    ]

    # Import here to avoid circular dependency
    from common import curl_json_or_exit

    result: dict[str, Any] = curl_json_or_exit(SCRIPT, curl_args)
    return result


def list_applications(
    cfg: EnvConfig,
    correlation_id: str,
    get_all: bool = False,
    max_pages: int = DEFAULT_MAX_PAGES,
) -> list[dict[str, Any]]:
    """Fetch applications from API with optional pagination.

    Why: Matches NG Client query parameters (include=metadata, pageSize=100).
    """
    url = f"{cfg.apisec_api_url}/applications"
    # Query parameters matching NG Client
    params: dict[str, str] = {
        "include": "metadata",
        "pageSize": str(DEFAULT_PAGE_SIZE),
    }

    logger.info("fetching_applications", extra={
        "correlation_id": correlation_id,
        "get_all": get_all,
    })

    # Get first page
    data = make_request(cfg, url, params)
    applications: list[dict[str, Any]] = data.get("applications", [])

    if not get_all:
        logger.info("applications_fetched", extra={
            "correlation_id": correlation_id,
            "count": len(applications),
            "page": "first",
        })
        return applications

    # Pagination: fetch remaining pages using nextToken (matches NG Client)
    page_count = 1
    next_token = data.get("nextToken")

    while next_token and page_count < max_pages:
        page_count += 1
        logger.debug("fetching_page", extra={
            "correlation_id": correlation_id,
            "page": page_count,
        })
        params["nextToken"] = next_token
        data = make_request(cfg, url, params)

        page_apps = data.get("applications", [])
        applications.extend(page_apps)
        next_token = data.get("nextToken")

        logger.debug("page_fetched", extra={
            "correlation_id": correlation_id,
            "page": page_count,
            "count": len(page_apps),
        })

    logger.info("all_applications_fetched", extra={
        "correlation_id": correlation_id,
        "total_count": len(applications),
        "pages": page_count,
    })
    return applications


def get_project_instances(cfg: EnvConfig, app_id: str) -> list[Instance]:
    """Fetch instances for a specific application."""
    url = f"{cfg.apisec_api_url}/applications/{app_id}"

    try:
        data = make_request(cfg, url)
        instances_data = data.get("instances", [])

        instances = []
        for inst in instances_data:
            instance = Instance(
                instance_id=inst.get("instanceId", "Unknown"),
                host_url=inst.get("hostUrl", "Unknown"),
                updated_at=inst.get("updatedAt"),
            )
            instances.append(instance)

        return instances
    except Exception as e:
        print(f"⚠️  Warning: Failed to fetch instances for app {app_id}: {e}", file=sys.stderr)
        return []


def fetch_all_app_instances(
    cfg: EnvConfig, correlation_id: str, get_all: bool = False, max_pages: int = DEFAULT_MAX_PAGES
) -> list[Application]:
    """Fetch all applications with their instances."""
    # Get applications list
    apps_data = list_applications(cfg, correlation_id, get_all, max_pages)

    if not apps_data:
        logger.warning("no_applications_found", extra={"correlation_id": correlation_id})
        return []

    # Fetch instances for each application
    logger.info("fetching_instances", extra={
        "correlation_id": correlation_id,
        "app_count": len(apps_data),
    })
    applications = []

    for idx, app_data in enumerate(apps_data, 1):
        app_id = app_data.get("applicationId", "Unknown")
        app_name = app_data.get("applicationName", "Unnamed")
        app_type = app_data.get("applicationType", "Unknown")
        updated_at = app_data.get("updatedAt", "Unknown")

        # Show progress
        if idx % 10 == 0 or idx == len(apps_data):
            logger.debug("fetch_progress", extra={
                "correlation_id": correlation_id,
                "processed": idx,
                "total": len(apps_data),
            })

        # Fetch instances
        instances = get_project_instances(cfg, app_id)

        application = Application(
            app_id=app_id,
            app_name=app_name,
            app_type=app_type,
            updated_at=updated_at,
            instances=instances,
        )
        applications.append(application)

    logger.info("instances_fetched_complete", extra={
        "correlation_id": correlation_id,
        "app_count": len(applications),
        "total_instances": sum(len(app.instances) for app in applications),
    })
    return applications


def display_table(applications: list[Application]) -> None:
    """Display applications and instances in a formatted table."""
    display_simple(applications)


def display_simple(applications: list[Application]) -> None:
    """Display applications in simple text format with full data (no truncation)."""
    # Calculate max widths dynamically
    max_name = max((len(app.app_name) for app in applications), default=20)
    max_url = max(
        (len(inst.host_url) for app in applications for inst in app.instances),
        default=20
    )
    max_name = max(max_name, 20)  # Minimum 20
    max_url = max(max_url, 20)    # Minimum 20
    
    # Fixed widths for IDs (UUIDs are 36 chars)
    app_id_width = 38
    inst_id_width = 38
    type_width = 18
    
    total_width = max_name + max_url + app_id_width + inst_id_width + type_width + 4
    
    print("\n" + "=" * total_width)
    print(f"{'App Name':<{max_name}} {'Host URL':<{max_url}} {'App ID':<{app_id_width}} {'Instance ID':<{inst_id_width}} {'Type':<{type_width}}")
    print("=" * total_width)

    total_instances = 0
    for app in applications:
        if app.instances:
            for instance in app.instances:
                print(
                    f"{app.app_name:<{max_name}} {instance.host_url:<{max_url}} "
                    f"{app.app_id:<{app_id_width}} {instance.instance_id:<{inst_id_width}} {app.app_type:<{type_width}}"
                )
                total_instances += 1
        else:
            print(
                f"{app.app_name:<{max_name}} {'No instances':<{max_url}} "
                f"{app.app_id:<{app_id_width}} {'None':<{inst_id_width}} {app.app_type:<{type_width}}"
            )

    print("=" * total_width)
    print(f"\n✓ Found {len(applications)} applications with {total_instances} total instances\n")


def format_as_json(applications: list[Application]) -> list[dict[str, Any]]:
    """Convert applications to JSON-serializable format.

    Why: Provides structured output for programmatic consumption.
    """
    data = []
    for app in applications:
        for instance in app.instances:
            data.append(
                {
                    "app_name": app.app_name,
                    "host_url": instance.host_url,
                    "app_id": app.app_id,
                    "instance_id": instance.instance_id,
                    "type": app.app_type,
                    "updated": instance.updated_at or app.updated_at,
                }
            )

        if not app.instances:
            # App with no instances
            data.append(
                {
                    "app_name": app.app_name,
                    "host_url": "No instances",
                    "app_id": app.app_id,
                    "instance_id": "None",
                    "type": app.app_type,
                    "updated": app.updated_at,
                }
            )

    return data


def save_to_json(applications: list[Application], output_file: str) -> None:
    """Save applications and instances to JSON file."""
    from pathlib import Path

    data = format_as_json(applications)
    Path(output_file).write_text(json.dumps(data, indent=2))
    print(f"✓ Results saved to {output_file}", file=sys.stderr)


def main() -> None:
    """Main entry point."""
    setup_logging()

    parser = argparse.ArgumentParser(
        description="Fetch APIsec NG applications and instances",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  # Human-readable table (default)
  uv run python scripts/get_apps_instances.py

  # JSON output to stdout
  uv run python scripts/get_apps_instances.py --format json

  # Get all apps and save to file
  uv run python scripts/get_apps_instances.py --get-all --output apps.json

  # Pipe to jq for filtering
  uv run python scripts/get_apps_instances.py --format json | \
      jq '.[] | select(.app_name | contains("Test"))'

Environment Variables:
  APISEC_API_TOKEN    Required. API token for authentication
  APISEC_API_URL      Optional. API URL (default: https://your-tenant.apisecapps.com/v1)
        """,
    )

    parser.add_argument(
        "--get-all", action="store_true", help="Retrieve all applications using pagination"
    )
    parser.add_argument(
        "--max-pages",
        type=int,
        default=DEFAULT_MAX_PAGES,
        help=f"Maximum pages to fetch when using --get-all (default: {DEFAULT_MAX_PAGES})",
    )
    parser.add_argument(
        "--output",
        "-o",
        type=str,
        help="Save results to JSON file (recommended for programmatic use)",
    )
    parser.add_argument(
        "--format",
        choices=["table", "json"],
        default="table",
        help="Output format: table (human-readable) or json (stdout, machine-readable)",
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")

    args = parser.parse_args()

    # Load config from environment (uses lib/common.py)
    cfg = load_config()
    
    # Generate correlation ID for request tracing
    correlation_id = new_correlation_id()
    
    logger.info("get_apps_instances_started", extra={
        "correlation_id": correlation_id,
        "get_all": args.get_all,
        "max_pages": args.max_pages,
        "output_format": args.format,
    })

    # Fetch applications and instances
    applications = fetch_all_app_instances(cfg, correlation_id, args.get_all, args.max_pages)

    if not applications:
        logger.warning("no_applications_to_display", extra={"correlation_id": correlation_id})
        # For JSON output, still return valid envelope
        from common import ok_json
        ok_json(SCRIPT, {
            "applications": [],
            "total_count": 0,
            "total_instances": 0,
        })
        sys.exit(0)

    # Prepare data
    app_data = format_as_json(applications)
    total_instances = sum(len(app.instances) for app in applications)
    
    # Write receipt for audit trail
    receipt = {
        "total_applications": len(applications),
        "total_instances": total_instances,
        "get_all": args.get_all,
        "applications": app_data[:10]  # First 10 for receipt
    }
    write_receipt(Path(cfg.apisec_output_dir), SCRIPT, receipt)
    
    logger.info("get_apps_instances_completed", extra={
        "correlation_id": correlation_id,
        "app_count": len(applications),
        "instance_count": total_instances,
    })

    # Display or save results
    if args.output:
        # Save to file
        save_to_json(applications, args.output)
        from common import ok_json
        ok_json(SCRIPT, {
            "output_file": args.output,
            "total_applications": len(applications),
            "total_instances": total_instances,
        })
    elif args.format == "json":
        # Output JSON envelope to stdout for piping
        from common import ok_json
        ok_json(SCRIPT, {
            "applications": app_data,
            "total_applications": len(applications),
            "total_instances": total_instances,
        })
    else:
        # Display human-readable table
        display_table(applications)
        # Still output JSON envelope for pipeline compatibility
        from common import ok_json
        ok_json(SCRIPT, {
            "total_applications": len(applications),
            "total_instances": total_instances,
            "format": "table_displayed",
        })


if __name__ == "__main__":
    main()
