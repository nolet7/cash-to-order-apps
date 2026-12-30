#!/usr/bin/env bash
# Verify the demo login on every public HTTPS host. The password to expect comes from a protected file (first line).
# Optionally, a second protected file with per-application lines ("<app>: <user> / <password>") supplies previous
# passwords that must now be rejected. Nothing secret is printed: only pass/fail and HTTP status codes.
# Usage: scripts/gcp/verify-demo-logins.sh <expected-password-file> [previous-credentials-file]
set -euo pipefail
export MSYS_NO_PATHCONV=1
EXPECT_FILE="${1:?usage: verify-demo-logins.sh <expected-password-file> [previous-credentials-file]}"
PREV_FILE="${2:-}"
expect="$(head -n 1 "$EXPECT_FILE" | tr -d '\r')"
fail=0
login_status=""
login_body=""

# Sets login_status and login_body in the current shell (no subshell, so the body survives).
login_as() { # host password
  local out
  out="$(curl -s -w '\n%{http_code}' --max-time 30 -H 'Content-Type: application/json' \
    -d "{\"username\":\"ada.admin\",\"password\":\"$2\"}" "https://$1/v2/auth/login")"
  login_body="${out%$'\n'*}"
  login_status="${out##*$'\n'}"
}

previous_for() { # app -> previous password for that application, or empty
  [[ -n "$PREV_FILE" ]] || return 0
  grep "^$1:" "$PREV_FILE" | sed 's/^[^/]*\/ //' | head -n 1
}

for app in erp wms tms crm knowledge analytics edi; do
  host="$app.tech-reliant.com"
  login_as "$host" "$expect"
  code="$login_status"
  token="$(printf '%s' "$login_body" | python3 scripts/gcp/json-field.py access_token)"
  me="$(curl -s -o /dev/null -w '%{http_code}' --max-time 30 -H "Authorization: Bearer $token" "https://$host/v2/auth/me")"
  if [[ "$code" == "200" && -n "$token" && "$me" == "200" ]]; then
    echo "PASS  $host  new password: login $code, /v2/auth/me $me"
  else
    echo "FAIL  $host  new password: login $code, /v2/auth/me $me"; fail=$((fail + 1))
  fi
  # Demo data: an authenticated seeded collection returns content (Knowledge has no dashboard route; it uses its libraries).
  case "$app" in knowledge) demo_path=/v2/libraries ;; *) demo_path=/v2/dashboard ;; esac
  demo_out="$(curl -s -w '\n%{http_code}' --max-time 30 -H "Authorization: Bearer $token" "https://$host$demo_path")"
  demo_code="${demo_out##*$'\n'}"
  demo_size="$(printf '%s' "${demo_out%$'\n'*}" | wc -c)"
  if [[ "$demo_code" == "200" && "$demo_size" -gt 2 ]]; then
    echo "PASS  $host  $demo_path $demo_code with demo content (${demo_size} bytes)"
  else
    echo "FAIL  $host  $demo_path $demo_code (${demo_size} bytes)"; fail=$((fail + 1))
  fi
  ui_type="$(curl -s -o /dev/null -w '%{content_type}' --max-time 30 "https://$host/")"
  if [[ "$ui_type" == text/html* ]]; then
    echo "PASS  $host  frontend serves HTML"
  else
    echo "FAIL  $host  frontend content type '$ui_type'"; fail=$((fail + 1))
  fi
  if [[ "$app" == "erp" ]]; then
    order="$(curl -s -o /dev/null -w '%{http_code}' --max-time 30 -H "Authorization: Bearer $token" "https://$host/v2/sales-orders/ORD-10245")"
    if [[ "$order" == "200" ]]; then echo "PASS  $host  golden order ORD-10245 readable"; else echo "FAIL  $host  ORD-10245 returned $order"; fail=$((fail + 1)); fi
  fi
  prev="$(previous_for "$app")"
  if [[ -n "$prev" ]]; then
    login_as "$host" "$prev"
    if [[ "$login_status" == "401" ]]; then
      echo "PASS  $host  previous password rejected ($login_status)"
    else
      echo "FAIL  $host  previous password returned $login_status (expected 401)"; fail=$((fail + 1))
    fi
  fi
done

if [[ $fail -eq 0 ]]; then echo "all demo login checks passed"; else echo "$fail check(s) failed"; exit 1; fi
