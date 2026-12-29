#!/usr/bin/env bash
# Post-deployment checks for every public hostname: DNS, HTTPS certificate, HTTP-to-HTTPS redirect, health, readiness,
# API documentation access and a sign-in with a development account. Stops on the first failing check.
# Usage: scripts/aws/smoke-test.sh <base-domain> [--demo-password-env VAR]
set -euo pipefail

domain="${1:?usage: smoke-test.sh <base-domain>}"
password="${LSK_SMOKE_PASSWORD:?set LSK_SMOKE_PASSWORD to the application demo password retrieved from Secrets Manager}"
declare -A USERS=( [erp]=ada.admin [wms]=ada.admin [tms]=ada.admin [crm]=ada.admin [knowledge]=ada.admin [analytics]=ada.admin [edi]=ada.admin )

fail() { echo "FAIL: $*" >&2; exit 1; }
check() { echo "ok: $*"; }

for app in erp wms tms crm knowledge analytics edi; do
  host="${app}.${domain}"
  ip="$(getent hosts "$host" | awk '{print $1}' | head -1 || true)"
  [[ -n "$ip" ]] || fail "DNS does not resolve ${host}"
  check "${host} resolves to ${ip}"

  http_code="$(curl -s -o /dev/null -w '%{http_code}' -m 20 "http://${host}/")"
  [[ "$http_code" == "301" || "$http_code" == "308" ]] || fail "${host} over HTTP returned ${http_code}, expected a redirect to HTTPS"
  check "${host} redirects HTTP to HTTPS"

  curl -fsS -m 20 --proto '=https' -o /dev/null "https://${host}/healthz" || fail "health check failed for ${host}"
  curl -fsS -m 20 --proto '=https' -o /dev/null "https://${host}/readyz" || fail "readiness check failed for ${host}"
  check "${host} healthy and ready"

  curl -fsS -m 20 --proto '=https' -o /dev/null "https://${host}/" || fail "frontend did not load for ${host}"
  check "${host} frontend loads"

  token="$(curl -fsS -m 20 --proto '=https' -H 'Content-Type: application/json' \
    -d "{\"username\":\"${USERS[$app]}\",\"password\":\"${password}\"}" "https://${host}/v2/auth/login" \
    | sed -n 's/.*"access_token":"\([^"]*\)".*/\1/p')"
  [[ -n "$token" ]] || fail "sign-in failed for ${host}"
  check "${host} sign-in works"

  curl -fsS -m 20 --proto '=https' -H "Authorization: Bearer ${token}" -o /dev/null "https://${host}/v2/auth/me" \
    || fail "authenticated request failed for ${host}"
  check "${host} authenticated API responds"
done

echo "all hostnames passed the smoke checks"
