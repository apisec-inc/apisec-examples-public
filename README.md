# APIsec NG Examples (Python)

![Python](https://img.shields.io/badge/python-3.11%2B-3776ab.svg?logo=python&logoColor=white)
![License](https://img.shields.io/badge/license-MIT-green.svg?logo=opensourceinitiative&logoColor=white)

Minimal, production-quality Python examples for interacting with the APIsec NG API directly. These scripts run with `uv`, use `curl` under the hood (no external Python deps), and emit machine-friendly JSON envelopes ideal for CI/CD pipelines.

## What you can do

- Register an application from an OpenAPI spec (file or URL)
- Register an application with a host and spec together
- Add or list instances, show app and instance details
- Refresh an application's spec
- Trigger a scan and optionally wait for completion
- Delete an application
- Fetch protected OpenAPI specs (API Key / Basic / Bearer / OAuth2 client-credentials / custom headers)

All scripts follow an atomic approach — each does one thing well and chains cleanly into CI/CD workflows.

## Features

- Consistent JSON envelope for every command (`script`, `version`, `timestamp`, `request_id`, `status`, `data | error`)
- Actionable error messages with non-zero exit codes for pipelines
- Timestamped receipts written to `output/` for auditability
- Safe-by-default filesystem writes; `--force` to override guardrails
- Token normalization adds `Bearer` automatically when needed
- `--verbose` surfaces HTTP diagnostics

## Prerequisites

- bash or zsh shell
- `curl` and `jq` installed
- [`uv`](https://docs.astral.sh/uv/getting-started/installation/) (manages Python automatically)

## Quick Start

### 1. Configure environment

```bash
cp config/.exampleenv config/.env
```

Edit `config/.env` and set your APIsec NG Personal Access Token:

```bash
APISEC_API_TOKEN='your-pat-here'     # "Bearer " prefix not required
APISEC_TENANT="https://<your-tenant>.apisecapps.com/"
```

Then load it:

```bash
set -a; source config/.env; set +a
```

> On some Linux shells: `set -a; . config/.env; set +a`

### 2. Run a workflow

```bash
# Register an app from a local OpenAPI spec (creates one app + instance per spec server URL)
uv run python ./scripts/register_app_from_spec.py \
  --app-name "MY-FIRST-APP" --spec-file openapi.json | jq .

# Capture IDs from the response
export APISEC_APP_ID="<applicationId-from-response>"

# List instances
uv run python scripts/list_instances.py --app-id "${APISEC_APP_ID}" --format table

# Trigger a scan and wait for it to finish
export APISEC_INSTANCE_ID="<instanceId-from-response>"
uv run python scripts/run_scan.py \
  --app-id "${APISEC_APP_ID}" \
  --instance-id "${APISEC_INSTANCE_ID}" --wait
```

### 3. Interactive setup

```bash
uv run python ./scripts/setup_app.py --interactive \
  --app-name "MY-INTERACTIVE-APP" --spec-file openapi.json
```

## Project layout

```
scripts/             Atomic entry-point scripts (one operation per script)
scripts/examples/    Example workflow chains
lib/                 Shared helpers (no external Python dependencies)
config/              .exampleenv and auth profile examples
tests/               Unit, integration, and e2e tests
openapi.json         Public demo OpenAPI spec (crAPI / cozy-solace) for smoke tests
```

## Authentication model

- **APIsec API calls** use a Personal Access Token via `APISEC_API_TOKEN` (sent as `Authorization: Bearer <token>`).
- **Fetching protected OpenAPI specs from your own systems** uses a pluggable auth layer (`lib/auth_providers.py`) supporting API Key, Basic, Bearer login, OAuth2 client-credentials, and custom headers. See `config/auth-examples/` for templates.

These are independent — the PAT is the only credential you need to authenticate to the APIsec NG platform itself.

## Enterprise-ready qualities

- Deterministic CLI surfaces suitable for CI/CD
- Structured, actionable errors with explicit exit codes
- Audit-friendly timestamped receipts
- Guardrails against accidental writes outside the examples directory

## Contributing

- Optional pre-commit hooks: `uv run pre-commit install && uv run pre-commit run --all-files`
- Lint / type: `uv run ruff check . && uv run mypy .`
- Tests: `uv run pytest ./tests -q`

## License

MIT — see [`LICENSE.md`](./LICENSE.md).
