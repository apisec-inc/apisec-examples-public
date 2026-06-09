# Batch Fetch Update Reload
**Last Update**: 2025-11-04

## Usage

```bash
set -a; source config/.env; set +a

# Set default wait time (default: 20 seconds)
export SPEC_LOAD_WAIT_SECONDS=30

# Or override at runtime
uv run python ./scripts/examples/batch_fetch_update_reload.py \
  --mapping config/test_mapping_e2e.json \
  --env-prefix "TEST my prefix" \
  --spec-load-wait 25 \
  --update-mapping

```