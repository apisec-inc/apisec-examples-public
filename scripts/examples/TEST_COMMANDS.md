# Test Workflow Without Network Access

## Purpose

Test the register/reload/update workflow using existing spec files from `config/private/`, bypassing the fetch step that requires network access to protected APIs.

## Prerequisites

1. Set APIsec credentials:
```bash
export APISEC_API_TOKEN="Bearer <your-apisec-token>"
export APISEC_API_URL="https://api.apisecapps.com/v1"  # Optional
```

2. Ensure you have existing spec files in `config/private/`:
```
ESL Boomi TST DNA SCIM v2 Swagger.json
ESL Boomi TST Documents Swagger.json
ESL Boomi TST Persons Swagger.json
ESL Boomi TST SAF SCIM v2 Swagger.json
ESL Boomi TST Transactions Swagger.json
ESL Boomi TST Webhooks Swagger.json
```

## Test Commands

### Test 1: Single API (TEST environment)

```bash
# Test with just ONE API to verify end-to-end flow
uv run python scripts/examples/test_workflow_register_only.py \
  --env TEST \
  --import-file config/private/importAPIBoomiTST.json \
  --mapping config/test_mapping.json \
  --env-prefix TEST \
  --spec-dir config/private \
  --output-dir output \
  --limit 1 \
  --create-mapping
```

**Expected Result:**
- Creates 1 app in APIsec NG
- Updates `config/test_mapping.json` with `app_id` and `instance_id`
- Writes receipt to `output/test_workflow_register_only-<timestamp>.json`

### Test 2: All APIs (TEST environment)

```bash
# Test with ALL APIs from TST import file
uv run python scripts/examples/test_workflow_register_only.py \
  --env TEST \
  --import-file config/private/importAPIBoomiTST.json \
  --mapping config/test_mapping.json \
  --env-prefix TEST \
  --spec-dir config/private \
  --output-dir output
```

**Expected Result:**
- Processes 9 APIs
- Creates/reloads apps based on existing IDs in mapping
- Updates mapping file with any new IDs

### Test 3: Single API (DEV environment)

```bash
# Test with DEV environment
uv run python scripts/examples/test_workflow_register_only.py \
  --env DEV \
  --import-file config/private/importAPIBoomiDev.json \
  --mapping config/dev_mapping.json \
  --env-prefix DEV \
  --spec-dir config/private \
  --output-dir output \
  --limit 1 \
  --create-mapping
```

### Test 4: Idempotency Test (Re-run same command)

```bash
# Run TWICE to test reload (idempotency)
uv run python scripts/examples/test_workflow_register_only.py \
  --env TEST \
  --import-file config/private/importAPIBoomiTST.json \
  --mapping config/test_mapping.json \
  --env-prefix TEST \
  --spec-dir config/private \
  --output-dir output \
  --limit 1

# Run again - should reload instead of create
uv run python scripts/examples/test_workflow_register_only.py \
  --env TEST \
  --import-file config/private/importAPIBoomiTST.json \
  --mapping config/test_mapping.json \
  --env-prefix TEST \
  --spec-dir config/private \
  --output-dir output \
  --limit 1
```

**Expected Result:**
- First run: `"created": true`
- Second run: `"created": false` (reload instead of create)

### Test 5: With Scans

```bash
# Test with scan triggering
uv run python scripts/examples/test_workflow_register_only.py \
  --env TEST \
  --import-file config/private/importAPIBoomiTST.json \
  --mapping config/test_mapping.json \
  --env-prefix TEST \
  --spec-dir config/private \
  --output-dir output \
  --limit 1 \
  --scan
```

**Expected Result:**
- Creates/reloads app
- Triggers scan
- Returns `scan_id` in summary

## What This Tests

✅ **Mapping file logic**: Create/reload based on presence of IDs
✅ **App name derivation**: From mapping or auto-generated from URL
✅ **Host URL derivation**: From mapping or auto-generated from URL origin
✅ **Register flow**: Calls `register_app_with_host_and_spec.py`
✅ **Reload flow**: Calls `reload_spec.py` with options
✅ **Host URL update**: Calls `update_instance_host_url.py`
✅ **Scan triggering**: Calls `run_scan.py` (if `--scan` flag)
✅ **Idempotency**: IDs written immediately, reload on subsequent runs
✅ **Receipt generation**: JSON output + receipt file

## What This Does NOT Test

❌ **Fetch with auth**: Requires network access to protected APIs
❌ **OAuth2 token acquisition**: Requires token endpoint access
❌ **AUTH_JSON pattern**: Inline environment variable passing

## Verification

After running, check:

1. **Stdout**: JSON envelope with summary
   ```json
   {
     "script": "test_workflow_register_only",
     "status": "success",
     "data": {
       "status": "success",
       "summary": {
         "successful": 1,
         "failed": 0,
         "results": [...]
       }
     }
   }
   ```

2. **Mapping file updated**: `config/test_mapping.json` has `app_id` and `instance_id`

3. **Receipt file created**: `output/test_workflow_register_only-<timestamp>.json`

4. **APIsec NG UI**: Check that apps were created/reloaded correctly

## Spec File Naming

The script tries these patterns to match API URLs to spec files:

- `<service>.json`
- `<service>_openapi.json`
- `<service title case> Swagger.json`

For `https://api.example.com/rest/v1/persons/openapi.json`:
- Service: `v1_persons`
- Tries: `v1_persons.json`, `v1_persons_openapi.json`, `V1 Persons Swagger.json`

If spec file not found, check logs for `spec_file_not_found` with available files list.



