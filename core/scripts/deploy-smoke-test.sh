#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
#
# scripts/deploy-smoke-test.sh — verify a sane-core deploy is reachable
# and that the auth-providers endpoint advertises the methods we expect.
#
# Usage:
#     ./scripts/deploy-smoke-test.sh https://<DOMAIN>
#
# Exit codes:
#     0  all checks passed
#     1  argument missing or malformed
#     2  /api/v1/health failed
#     3  /api/v1/auth/providers failed
#     4  /api/v1/auth/providers returned an unexpected shape (missing
#        expected fields or no methods enabled)

set -euo pipefail

if [[ $# -ne 1 ]]; then
    echo "usage: $0 <base-url>" >&2
    echo "       $0 https://sane.example.com" >&2
    exit 1
fi

BASE_URL="${1%/}"  # strip trailing slash if present

if [[ ! "${BASE_URL}" =~ ^https?:// ]]; then
    echo "error: <base-url> must start with http:// or https://" >&2
    exit 1
fi

# Require jq for response parsing — clearer error than a parsing failure.
if ! command -v jq >/dev/null 2>&1; then
    echo "error: jq is required (brew install jq | apt install jq)" >&2
    exit 1
fi

echo "[smoke] target: ${BASE_URL}"

# ----------------------------------------------------------------------
# 1. /api/v1/health
# ----------------------------------------------------------------------
echo "[smoke] GET ${BASE_URL}/api/v1/health"
HEALTH_RESP=$(curl --fail --silent --show-error \
    --max-time 10 \
    "${BASE_URL}/api/v1/health" 2>&1) || {
    echo "[smoke] FAIL — health endpoint did not return 2xx" >&2
    echo "${HEALTH_RESP}" >&2
    exit 2
}

HEALTH_STATUS=$(echo "${HEALTH_RESP}" | jq -r '.status // empty')
HEALTH_VERSION=$(echo "${HEALTH_RESP}" | jq -r '.version // empty')

if [[ "${HEALTH_STATUS}" != "ok" ]]; then
    echo "[smoke] FAIL — health.status != 'ok' (got: ${HEALTH_STATUS:-<empty>})" >&2
    echo "  raw response: ${HEALTH_RESP}" >&2
    exit 2
fi

echo "[smoke]   status=${HEALTH_STATUS} version=${HEALTH_VERSION}"

# ----------------------------------------------------------------------
# 2. /api/v1/auth/providers — must report at least one enabled method
# ----------------------------------------------------------------------
echo "[smoke] GET ${BASE_URL}/api/v1/auth/providers"
PROV_RESP=$(curl --fail --silent --show-error \
    --max-time 10 \
    "${BASE_URL}/api/v1/auth/providers" 2>&1) || {
    echo "[smoke] FAIL — auth/providers endpoint did not return 2xx" >&2
    echo "${PROV_RESP}" >&2
    exit 3
}

# Validate the response shape: must have boolean `password`, boolean
# `magic_link`, and array `oauth`.
SHAPE_OK=$(echo "${PROV_RESP}" | jq -r '
    if (.password | type) == "boolean"
       and (.magic_link | type) == "boolean"
       and (.oauth | type) == "array"
    then "ok" else "bad" end' 2>/dev/null || echo "bad")

if [[ "${SHAPE_OK}" != "ok" ]]; then
    echo "[smoke] FAIL — auth/providers response shape unexpected" >&2
    echo "  expected fields: password (bool), magic_link (bool), oauth (array)" >&2
    echo "  raw response: ${PROV_RESP}" >&2
    exit 4
fi

PASSWORD=$(echo "${PROV_RESP}" | jq -r '.password')
MAGIC_LINK=$(echo "${PROV_RESP}" | jq -r '.magic_link')
OAUTH_LIST=$(echo "${PROV_RESP}" | jq -r '.oauth | join(",")')
OAUTH_COUNT=$(echo "${PROV_RESP}" | jq -r '.oauth | length')

echo "[smoke]   password=${PASSWORD} magic_link=${MAGIC_LINK} oauth=[${OAUTH_LIST}]"

# At least one method must be enabled — Pydantic Settings would have
# blocked startup otherwise, but verify here too as defense in depth.
if [[ "${PASSWORD}" != "true" \
   && "${MAGIC_LINK}" != "true" \
   && "${OAUTH_COUNT}" -eq 0 ]]; then
    echo "[smoke] FAIL — no auth methods are effectively enabled" >&2
    exit 4
fi

# ----------------------------------------------------------------------
# Done
# ----------------------------------------------------------------------
echo "[smoke] PASS — ${BASE_URL} is healthy and auth is configured"
