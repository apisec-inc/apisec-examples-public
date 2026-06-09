#!/usr/bin/env python3
# ruff: noqa: S101
# FIX: this test is not working yet DO NOT RUN
from __future__ import annotations

import json
import os
import subprocess
from pathlib import Path
from typing import cast

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "scripts"


def run(cmd: list[str]) -> tuple[int, str, str]:
    p = subprocess.run(cmd, capture_output=True, text=True, check=False)  # noqa: S603
    return p.returncode, p.stdout, p.stderr


def ensure_env() -> None:
    os.environ.setdefault("APISEC_API_URL", "https://api.apisecapps.com/v1")
    os.environ.setdefault("APISEC_API_TOKEN", "test-token")
    os.environ.setdefault("APISEC_OUTPUT_DIR", str(ROOT / "output"))


def parse_payload(out: str) -> dict[str, object]:
    return cast("dict[str, object]", json.loads(out or "{}"))


def test_envelope_structure_for_dry_run_register(tmp_path: Path) -> None:
    ensure_env()
    cmd = [
        "uv",
        "run",
        "python",
        str(SCRIPTS / "register_app_from_spec.py"),
        "--app-name",
        "X",
        "--spec-url",
        "https://example.com/openapi.json",
        "--dry-run",
    ]
    code, out, err = run(cmd)
    assert code == 0, err
    payload = parse_payload(out)
    assert payload["script"] == "register_app_from_spec"
    assert payload["version"] == "v1"
    assert payload["status"] == "success"
    assert "timestamp" in payload and "request_id" in payload
    assert isinstance(payload.get("data"), dict)


def test_run_scan_envelope_without_wait(tmp_path: Path) -> None:
    ensure_env()
    # Intentionally point to a non-reachable endpoint; we only assert envelope on immediate start
    os.environ["APISEC_API_URL"] = "https://api.invalid.local/v1"
    cmd = [
        "uv",
        "run",
        "python",
        str(SCRIPTS / "run_scan.py"),
        "--app-id",
        "A",
        "--instance-id",
        "I",
    ]
    code, out, err = run(cmd)
    # Non-zero allowed due to network; but the tool prints an error envelope
    # Accept either success (unlikely) or error envelope; just validate JSON
    payload = parse_payload(out or "{}")
    assert "script" in payload and "version" in payload and "status" in payload
