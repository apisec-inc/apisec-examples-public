#!/bin/bash
"""Example: Fetch protected spec and register as application.

Why: Demonstrates complete workflow for onboarding authenticated APIs,
showing proper error handling and JSON parsing patterns.

Usage:
  # Set environment variables
  export PROTECTED_API_URL="https://protected.example.com/openapi.json"
  export APP_NAME="Protected Example API"
  
  # Run the script
  ./scripts/examples/fetch_and_register.sh

  # Or with inline variables
  PROTECTED_API_URL="https://api.example.com/openapi.json" \
  APP_NAME="My API" \
  ./scripts/examples/fetch_and_register.sh

Prerequisites:
  - APISEC_API_TOKEN environment variable set
  - Auth configuration file at ./config/auth.json
  - jq installed for JSON parsing

Based on: Chaining_Recipes.md Recipe 1
"""

set -e  # Exit on any error
set -o pipefail  # Catch errors in pipes
set -u  # Error on undefined variables

# Configuration
PROTECTED_API_URL="${PROTECTED_API_URL:-}"
APP_NAME="${APP_NAME:-}"
AUTH_CONFIG="${AUTH_CONFIG:-./config/auth.json}"
OUTPUT_DIR="${OUTPUT_DIR:-output}"

# Colors for output
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
NC='\033[0m' # No Color

# Helper functions
log_info() {
    echo -e "${BLUE}ℹ ${NC} $1" >&2
}

log_success() {
    echo -e "${GREEN}✅${NC} $1" >&2
}

log_error() {
    echo -e "${RED}❌${NC} $1" >&2
}

log_warning() {
    echo -e "${YELLOW}⚠️ ${NC} $1" >&2
}

# Validate prerequisites
validate_prerequisites() {
    log_info "Validating prerequisites..."
    
    # Check jq
    if ! command -v jq &> /dev/null; then
        log_error "jq is required but not installed. Install with: brew install jq"
        exit 1
    fi
    
    # Check environment variables
    if [ -z "${PROTECTED_API_URL}" ]; then
        log_error "PROTECTED_API_URL environment variable not set"
        echo "Usage: PROTECTED_API_URL='https://...' APP_NAME='...' $0" >&2
        exit 1
    fi
    
    if [ -z "${APP_NAME}" ]; then
        log_error "APP_NAME environment variable not set"
        echo "Usage: PROTECTED_API_URL='https://...' APP_NAME='...' $0" >&2
        exit 1
    fi
    
    # Check auth config file
    if [ ! -f "${AUTH_CONFIG}" ]; then
        log_error "Auth config file not found: ${AUTH_CONFIG}"
        echo "Create auth config from template:" >&2
        echo "  cp config/auth-examples/api_key.example.auth.json config/auth.json" >&2
        exit 1
    fi
    
    # Check APISEC_API_TOKEN
    if [ -z "${APISEC_API_TOKEN:-}" ]; then
        log_error "APISEC_API_TOKEN environment variable not set"
        exit 1
    fi
    
    log_success "Prerequisites validated"
}

# Main workflow
main() {
    echo ""
    echo "=============================================="
    echo "  Fetch Protected Spec → Register Application"
    echo "=============================================="
    echo ""
    
    validate_prerequisites
    
    # Step 1: Fetch protected spec
    log_info "Step 1: Fetching protected OpenAPI spec..."
    log_info "  URL: ${PROTECTED_API_URL}"
    log_info "  Auth: ${AUTH_CONFIG}"
    
    if ! FETCH_RESULT=$(uv run python ./scripts/fetch_spec.py \
        --url "${PROTECTED_API_URL}" \
        --auth-from "${AUTH_CONFIG}" \
        --output-dir "${OUTPUT_DIR}" 2>/dev/null); then
        log_error "Failed to fetch spec"
        echo "${FETCH_RESULT}" | jq -r '.error.message // .error // .' >&2
        exit 1
    fi
    
    # Check fetch status
    FETCH_STATUS=$(echo "${FETCH_RESULT}" | jq -r '.status')
    if [ "${FETCH_STATUS}" != "success" ]; then
        log_error "Fetch failed: ${FETCH_STATUS}"
        echo "${FETCH_RESULT}" | jq '.error' >&2
        exit 1
    fi
    
    # Extract spec file path
    SPEC_FILE=$(echo "${FETCH_RESULT}" | jq -r '.data.output_file')
    
    if [ -z "${SPEC_FILE}" ] || [ "${SPEC_FILE}" = "null" ]; then
        log_error "No spec file in response"
        echo "${FETCH_RESULT}" | jq '.' >&2
        exit 1
    fi
    
    log_success "Fetched spec: ${SPEC_FILE}"
    
    # Step 2: Register application
    log_info "Step 2: Registering application in APIsec..."
    log_info "  App Name: ${APP_NAME}"
    log_info "  Spec File: ${SPEC_FILE}"
    
    if ! REGISTER_RESULT=$(uv run python ./scripts/register_app_from_spec.py \
        --app-name "${APP_NAME}" \
        --spec-file "${SPEC_FILE}" 2>/dev/null); then
        log_error "Failed to register application"
        echo "${REGISTER_RESULT}" | jq -r '.error.message // .error // .' >&2
        exit 1
    fi
    
    # Check registration status
    REGISTER_STATUS=$(echo "${REGISTER_RESULT}" | jq -r '.status')
    if [ "${REGISTER_STATUS}" != "success" ]; then
        log_error "Registration failed: ${REGISTER_STATUS}"
        echo "${REGISTER_RESULT}" | jq '.error' >&2
        exit 1
    fi
    
    # Extract application and instance IDs
    APP_ID=$(echo "${REGISTER_RESULT}" | jq -r '.data.applicationId')
    INSTANCE_IDS=$(echo "${REGISTER_RESULT}" | jq -r '.data.instanceIds[]')
    FIRST_INSTANCE=$(echo "${INSTANCE_IDS}" | head -n1)
    INSTANCE_COUNT=$(echo "${INSTANCE_IDS}" | wc -l | tr -d ' ')
    
    log_success "Registered application: ${APP_ID}"
    log_success "Created ${INSTANCE_COUNT} instance(s)"
    
    # Step 3: Output summary
    echo ""
    echo "=============================================="
    echo "  Summary"
    echo "=============================================="
    echo ""
    echo "Application Name:  ${APP_NAME}"
    echo "Application ID:    ${APP_ID}"
    echo "Spec File:         ${SPEC_FILE}"
    echo "Instance Count:    ${INSTANCE_COUNT}"
    echo "First Instance ID: ${FIRST_INSTANCE}"
    echo ""
    echo "Next Steps:"
    echo "  • Run scan:"
    echo "      uv run python ./scripts/run_scan.py \\"
    echo "        --app-id ${APP_ID} \\"
    echo "        --instance-id ${FIRST_INSTANCE}"
    echo ""
    echo "  • List all instances:"
    echo "      uv run python ./scripts/list_instances.py \\"
    echo "        --app-id ${APP_ID}"
    echo ""
    echo "  • Delete application:"
    echo "      uv run python ./scripts/delete_application.py \\"
    echo "        --app-id ${APP_ID}"
    echo ""
    
    # Output machine-readable result
    RESULT_JSON=$(cat <<EOF
{
  "status": "success",
  "workflow": "fetch_and_register",
  "app_name": "${APP_NAME}",
  "app_id": "${APP_ID}",
  "spec_file": "${SPEC_FILE}",
  "instance_count": ${INSTANCE_COUNT},
  "first_instance_id": "${FIRST_INSTANCE}"
}
EOF
)
    
    echo "${RESULT_JSON}"
}

# Run main function
main

