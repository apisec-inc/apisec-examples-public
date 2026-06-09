.PHONY: help reg-file reg-url refresh-file scan scan-wait scan-status batch-automation fetch-specs validate-chain examples list-instances delete-app setup-app

# Defaults (override on the command line, e.g. `make reg-file APISEC_APP_NAME=MyApp`)
APISEC_APP_NAME ?= cozy-solace
SPEC_FILE ?= cozy-solace-vs.json
SPEC_URL ?= https://cozy-solace-staging.up.railway.app/api/openapi.json
CONFIG_FILE ?= config/importAPI.json
PY ?= python
RUN ?= uv run

.DEFAULT_GOAL := help

help:
	@echo "Available targets:"
	@echo ""
	@echo "📋 Core Workflows:"
	@echo "  reg-file         - Register app from spec file (APISEC_APP_NAME,SPEC_FILE)"
	@echo "  reg-url          - Register app from spec URL (APISEC_APP_NAME,SPEC_URL)"
	@echo "  refresh-file     - Refresh instance spec from file (APISEC_APP_ID,SPEC_FILE)"
	@echo "  scan             - Trigger a scan (returns immediately)"
	@echo "  scan-wait        - Trigger a scan and wait for completion"
	@echo "  scan-status      - Check status of most recent scan"
	@echo ""
	@echo "🚀 Batch Automation:"
	@echo "  batch-automation - Complete batch fetch → register → scan workflow (CONFIG_FILE)"
	@echo "  fetch-specs      - Batch fetch all specs with auth (CONFIG_FILE)"
	@echo ""
	@echo "🔧 Utilities:"
	@echo "  validate-chain   - Validate chaining workflow components"
	@echo "  list-instances   - List all instances for an app (APISEC_APP_ID)"
	@echo "  delete-app       - Delete an application (APISEC_APP_ID)"
	@echo "  setup-app        - Setup app with host and spec (APISEC_APP_NAME,SPEC_FILE,SPEC_URL)"
	@echo "  examples         - Show example commands"
	@echo ""
	@echo "Examples:"
	@echo "  make reg-file APISEC_APP_NAME=CozySolace SPEC_FILE=cozy-solace-vs.json"
	@echo "  make reg-url APISEC_APP_NAME=CozySolace SPEC_URL=https://cozy-solace-staging.up.railway.app/api/openapi.json"
    @echo "  make refresh-file SPEC_FILE=cozy-solace-vs.json"
    @echo "  make scan"
    @echo "  make scan-status"	@echo "  make batch-automation CONFIG_FILE=config/private/importAPI.json"
	@echo "  make fetch-specs CONFIG_FILE=config/importAPI.json"
	@echo "  make validate-chain"

reg-file:
	$(RUN) $(PY) scripts/register_app_from_spec.py --app-name "$(APISEC_APP_NAME)" --spec-file "$(SPEC_FILE)"

reg-url:
	$(RUN) $(PY) scripts/register_app_from_spec.py --app-name "$(APISEC_APP_NAME)" --spec-url "$(SPEC_URL)"

refresh-file:
	$(RUN) $(PY) scripts/refresh_instance_spec.py --app-id "$$APISEC_APP_ID" --spec-file "$(SPEC_FILE)"

scan:
	$(RUN) $(PY) scripts/run_scan.py --app-id "$$APISEC_APP_ID" --instance-id "$$APISEC_INSTANCE_ID"

scan-wait:
	$(RUN) $(PY) scripts/run_scan.py --app-id "$$APISEC_APP_ID" --instance-id "$$APISEC_INSTANCE_ID" --wait

scan-status:
	$(RUN) $(PY) scripts/check_scan_status.py --app-id "$$APISEC_APP_ID" --instance-id "$$APISEC_INSTANCE_ID"

# Batch Automation Targets
batch-automation:
	@echo "🚀 Running complete batch automation workflow..."
	$(RUN) $(PY) scripts/examples/batch_fetch_register_scan.py --config "$(CONFIG_FILE)"

fetch-specs:
	@echo "📥 Batch fetching all specs with authentication..."
	$(RUN) $(PY) scripts/fetch_specs_with_auth.py --config "$(CONFIG_FILE)"

# Utility Targets
validate-chain:
	@echo "🔍 Validating chaining workflow components..."
	$(RUN) $(PY) scripts/validate_chain.py

list-instances:
	@echo "📋 Listing instances for application..."
	$(RUN) $(PY) scripts/list_instances.py --app-id "$$APISEC_APP_ID"

delete-app:
	@echo "🗑️  Deleting application..."
	$(RUN) $(PY) scripts/delete_application.py --app-id "$$APISEC_APP_ID"

setup-app:
	@echo "⚙️  Setting up application with host and spec..."
	$(RUN) $(PY) scripts/setup_app.py --app-name "$(APISEC_APP_NAME)" --spec-file "$(SPEC_FILE)" --spec-url "$(SPEC_URL)"

examples:
	@echo "📚 Example Commands:"
	@echo ""
	@echo "Single API Workflow:"
	@echo "  make reg-file APISEC_APP_NAME=MyAPI SPEC_FILE=my-api.json"
	@echo "  make scan APISEC_APP_ID=app123 APISEC_INSTANCE_ID=inst456"
	@echo ""
	@echo "Batch Automation:"
	@echo "  make batch-automation CONFIG_FILE=config/private/importAPI.json"
	@echo "  make fetch-specs CONFIG_FILE=config/importAPI.json"
	@echo ""
	@echo "Utilities:"
	@echo "  make validate-chain"
	@echo "  make list-instances APISEC_APP_ID=app123"
	@echo "  make delete-app APISEC_APP_ID=app123"
	@echo "  make scan-status APISEC_APP_ID=app123 APISEC_INSTANCE_ID=inst456"
