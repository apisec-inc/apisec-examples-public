# get_apps_instances.py
**Last Update**: 2025-11-04

## Usage:

```bash
# First test (gets 1 page ofup to 50 applications)
uv run python scripts/get_apps_instances.py

# Full usage to get all applications-instances
uv run python scripts/get_apps_instances.py --get-all

# Pure JSON for piping to other scripts (returns count)
uv run python scripts/get_apps_instances.py --format json | jq '.data.total_applications'
uv run python scripts/get_apps_instances.py --get-all --format json | jq '.data.total_applications'

# Save to file (should not need this--output is always in output dir)
#    just check for `ls -lh output/get_apps_instances-*.json`
uv run python scripts/get_apps_instances.py --get-all --output apps.json

# Check for the receipts in output 
ls -lh output/get_apps_instances-*.json

# Use the listed app ids to get all the details about one app
uv run python scripts/list_instances.py --app-id {app_id}
```