#!/usr/bin/env bash
# Post-deployment checks for every public hostname on tech-reliant.com: DNS, HTTPS certificate, HTTP-to-HTTPS redirect,
# health, readiness, frontend and a sign-in. Stops on the first failing check. A pending certificate is a failure, not a pass.
# Usage: LSK_SMOKE_PASSWORD=<demo password from Secret Manager> scripts/gcp/smoke-test.sh [domain]
set -euo pipefail

domain="${1:-tech-reliant.com}"
password="${LSK_SMOKE_PASSWORD:?set LSK_SMOKE_PASSWORD to the demo password from Secret Manager (lsk-<env>-<app>-runtime, DEMO_PASSWORD)}"

fail() { echo "FAIL: $*" >&2; exit 1; }
check() { echo "ok: $*"; }

for app in erp wms tms crm knowledge analytics edi; do
  host="${app}.${domain}"
  ip="$(getent hosts "$host" | awk '{print $1}' | head -1 || true)"
  [[ -n "$ip" ]] || fail "DNS does not resolve ${host} (create the A record first)"
  check "${host} resolves to ${ip}"

  http_code="$(curl -s -o /dev/null -w '%{http_code}' -m 20 "http://${host}/" || true)"
  [[ "$http_code" == "301" || "$http_code" == "308" ]] || fail "${host} over HTTP returned ${http_code}, expected a redirect to HTTPS"
  check "${host} redirects HTTP to HTTPS"

  curl -fsS -m 20 --proto '=https' -o /dev/null "https://${host}/healthz" || fail "health check failed for ${host} (certificate may still be provisioning)"
  curl -fsS -m 20 --proto '=https' -o /dev/null "https://${host}/readyz" || fail "readiness check failed for ${host}"
  check "${host} healthy and ready"

  curl -fsS -m 20 --proto '=https' -o /dev/null "https://${host}/" || fail "frontend did not load for ${host}"
  check "${host} frontend loads"

  token="$(curl -fsS -m 20 --proto '=https' -H 'Content-Type: application/json' \
    -d "{\"username\":\"ada.admin\",\"password\":\"${password}\"}" "https://${host}/v2/auth/login" \
    | sed -n 's/.*"access_token":"\([^"]*\)".*/\1/p')"
  [[ -n "$token" ]] || fail "sign-in failed for ${host}"
  check "${host} sign-in works"

  curl -fsS -m 20 --proto '=https' -H "Authorization: Bearer ${token}" -o /dev/null "https://${host}/v2/auth/me" \
    || fail "authenticated request failed for ${host}"
  check "${host} authenticated API responds"
done
echo "all hostnames passed the smoke checks"
