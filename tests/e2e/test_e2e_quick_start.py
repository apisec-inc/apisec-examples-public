#!/usr/bin/env python3
# ruff: noqa: E501,S101,S603,S607
# FIX: this test is not working yet DO NOT RUN
from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

pytestmark = pytest.mark.e2e
ROOT = Path(__file__).resolve().parents[1]
OUTPUT_DIR = ROOT / "output"
LOG_FILE = OUTPUT_DIR / "e2e_quick_start.log"


# You can also list commands in tests/e2e_commands.txt (one per line). This makes
# them easy to copy/paste into a terminal. Lines starting with '#' are ignored.
DEFAULT_COMMANDS: list[str] = [
    "source .venv/bin/activate",
    "source config/.env",
    "set -a; source config/.env; set +a",
    "uv run python ./scripts/register_app_from_spec.py --app-name \"e2e_20250929_cozy\" --spec-file openapi.json | jq .",
    # creates app w no instances
    "uv run python ./scripts/register_app_from_spec.py --app-name \"e2e_20250929_cozy_URL\" --spec-url \"https://cozy-solace-staging.up.railway.app/api/openapi.json\" | jq .",
    ""
]


def _load_commands() -> list[str]:
    cfg = ROOT / "tests" / "e2e_commands.txt"
    if not cfg.exists():
        return list(DEFAULT_COMMANDS)
    lines = []
    for raw in cfg.read_text(encoding="utf-8").splitlines():
        s = raw.strip()
        if not s or s.startswith("#"):
            continue
        lines.append(s)
    return lines or list(DEFAULT_COMMANDS)


def _build_script(commands: list[str]) -> str:
    lines: list[str] = []
    for cmd in commands:
        # Temporarily disable 'nounset' while sourcing .env to avoid unbound var errors
        if "source config/.env" in cmd:
            lines.append("set +u")
            lines.append(cmd)
            lines.append("set -u")
        else:
            lines.append(cmd)
        # After registering an app from spec, assert the latest receipt has an applicationId
        if "register_app_from_spec.py" in cmd:
            lines.append("assert_latest_register_receipt_has_app_id")
    joined = "\n".join(lines)
    return f"""#!/usr/bin/env bash
set -Eeuo pipefail
IFS=$'\n\t'

mkdir -p "{OUTPUT_DIR}"
: > "{LOG_FILE}"

exec > >(tee -a "{LOG_FILE}") 2>&1

echo "E2E QUICK_START begin: $(date -Iseconds)"

cd "{ROOT}"

# Validate latest register_app_from_spec receipt contains a non-empty applicationId
assert_latest_register_receipt_has_app_id() {{
  local latest
  latest=$(ls -t "{OUTPUT_DIR}/register_app_from_spec-"*.json 2>/dev/null | head -1 || true)
  if [[ -z "$latest" || ! -f "$latest" ]]; then
    echo "No register_app_from_spec receipt found in {OUTPUT_DIR}" >&2
    return 1
  fi
  local app_id
  app_id=$(jq -r '.applicationId // empty' "$latest" 2>/dev/null || true)
  if [[ -z "$app_id" ]]; then
    echo "Missing applicationId in $latest" >&2
    return 1
  fi
  echo "Validated applicationId=$app_id from $latest"
}}

{joined}

echo "E2E QUICK_START done: $(date -Iseconds)"
"""


def _tail_file(path: Path, lines: int = 120) -> str:
    try:
        text = path.read_text(encoding="utf-8")
    except Exception as exc:  # pragma: no cover - best-effort logging
        return f"(no log available: {exc})"
    parts = text.splitlines(keepends=True)
    return "".join(parts[-lines:])


def test_quick_start_e2e(tmp_path: Path) -> None:
    commands = _load_commands()
    if not commands:
        pytest.skip("No QUICK_START commands configured yet")

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    script_path = tmp_path / "e2e_quick_start.sh"
    script_path.write_text(_build_script(commands), encoding="utf-8")
    script_path.chmod(0o755)

    proc = subprocess.run(["bash", str(script_path)], text=True, capture_output=True, check=False)
    if proc.returncode != 0:
        tail = _tail_file(LOG_FILE)
        pytest.fail(f"E2E QUICK_START failed with code {proc.returncode}\n\n{tail}")


