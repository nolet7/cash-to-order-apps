#!/usr/bin/env bash
# Policy-as-code check for KMS destruction safeguards. Runs in CI and before any plan is approved.
#
# Static checks (no cloud access):
#   1. Production must use the protected KMS module (literal prevent_destroy), never the shared development module.
#   2. Every KMS resource in the protected module must carry prevent_destroy = true.
#   3. Development may use the shared module (teardown allowed).
# Plan check (optional): given a plain-text plan, fail if any KMS key or key ring is destroyed or replaced, unless
#   LSK_AUTHORIZED_KMS_DESTROY holds the sha256 of that plan file, recorded by the owner's explicit approval.
#
# Usage: scripts/gcp/check-production-safeguards.sh [path/to/plan.txt]
set -euo pipefail

root="infrastructure/gcp"
failures=0
fail() { echo "FAIL  $*"; failures=$((failures + 1)); }
pass() { echo "PASS  $*"; }

prod="${root}/environments/production/main.tf"
protected="${root}/modules/kms-protected/main.tf"
shared="${root}/modules/kms/main.tf"

if grep -q 'modules/kms-protected"' "$prod"; then pass "production uses the protected KMS module"; else fail "production does not use modules/kms-protected"; fi
if grep -q 'modules/kms"' "$prod"; then fail "production references the shared (unprotected) KMS module"; else pass "production does not reference the shared KMS module"; fi

keys_protected=$(grep -c 'prevent_destroy = true' "$protected" || true)
if [[ "$keys_protected" -ge 2 ]]; then pass "protected module sets prevent_destroy on key ring and key ($keys_protected literals)"; else fail "protected module has $keys_protected prevent_destroy literal(s); expected 2"; fi

if grep -Eq '^[[:space:]]*prevent_destroy[[:space:]]*=' "$shared"; then fail "shared module carries prevent_destroy (development teardown would be blocked)"; else pass "shared module carries no prevent_destroy (development teardown allowed)"; fi

if grep -rq 'prevent_destroy *= *var\.' "$root" 2>/dev/null; then fail "prevent_destroy is set from a variable (Terraform requires a literal)"; else pass "no prevent_destroy is set from a variable"; fi

if [[ $# -ge 1 ]]; then
  plan="$1"
  [[ -f "$plan" ]] || { echo "no plan file at $plan" >&2; exit 1; }
  if grep -E 'google_kms_(crypto_key|key_ring).*(will be destroyed|must be replaced)' "$plan" >/dev/null; then
    expected="$(sha256sum "$plan" | cut -d' ' -f1)"
    if [[ "${LSK_AUTHORIZED_KMS_DESTROY:-}" == "$expected" ]]; then
      pass "KMS destruction in plan is authorized by the owner (plan hash matches)"
    else
      fail "plan destroys or replaces a KMS key or key ring without an explicit authorization for this plan's hash"
    fi
  else
    pass "plan does not destroy or replace any KMS key or key ring"
  fi
fi

if [[ $failures -gt 0 ]]; then echo "safeguard check failed: $failures"; exit 1; fi
echo "safeguard check passed"
