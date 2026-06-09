#!/usr/bin/env bash
if [[ -z "${BASH_VERSINFO:-}" || "${BASH_VERSINFO[0]}" -lt 4 ]]; then echo "Requires Bash >= 4"; exit 2; fi

# Source this file in your shell: `source scripts/aliases.sh`
# Optional env: APISEC_APP_NAME, SPEC_FILE, SPEC_URL
# Required for some commands: APISEC_APP_ID, APISEC_INSTANCE_ID

alias apisec_reg_file='uv run python scripts/register_app_from_spec.py \
  --app-name "${APISEC_APP_NAME:-Demo}" --spec-file "${SPEC_FILE:-openapi.json}"'

alias apisec_reg_url='uv run python scripts/register_app_from_spec.py \
  --app-name "${APISEC_APP_NAME:-Demo}" --spec-url "${SPEC_URL:-https://cozy-solace-staging.up.railway.app/api/openapi.json}"'

# Instance-specific reload (replaces refresh_instance_spec.py)
alias apisec_reload_file='uv run python scripts/reload_spec.py \
  --app-id "${APISEC_APP_ID:?set APISEC_APP_ID}" \
  --instance-id "${APISEC_INSTANCE_ID:?set APISEC_INSTANCE_ID}" \
  --spec-file "${SPEC_FILE:-openapi.json}"'

# Reload from URL variant
alias apisec_reload_url='uv run python scripts/reload_spec.py \
  --app-id "${APISEC_APP_ID:?set APISEC_APP_ID}" \
  --instance-id "${APISEC_INSTANCE_ID:?set APISEC_INSTANCE_ID}" \
  --spec-url "${SPEC_URL:?set SPEC_URL}"'

alias apisec_scan_wait='uv run python scripts/run_scan.py \
  --app-id "${APISEC_APP_ID:?set APISEC_APP_ID}" --instance-id "${APISEC_INSTANCE_ID:?set APISEC_INSTANCE_ID}" --wait'

# List instances for current app in table format
alias apisec_list_instances='uv run python scripts/list_instances.py \
  --app-id "${APISEC_APP_ID:?set APISEC_APP_ID}" --format table'
