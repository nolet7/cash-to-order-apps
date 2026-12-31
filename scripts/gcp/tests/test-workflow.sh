#!/usr/bin/env bash
# Offline regression tests for the GCP workflow guards. Makes no cloud or cluster calls and deletes nothing.
# Checks: every script parses; teardown refuses a wrong approval token; start refuses an unknown step; no script carries the
# project identifier or a literal demo password.
set -uo pipefail
cd "$(dirname "$0")/../../.."

scratch="$(mktemp -d)"
trap 'rm -rf "$scratch"' EXIT
# The real identifiers come from the protected local files or the caller's environment, never from this file.
real_project="${LSK_GCP_PROJECT_ID:-$(sed -n 's/^LSK_GCP_PROJECT_ID=//p' "$HOME/.lsk-config/gcp-environment.env" 2>/dev/null)}"
real_password="$(head -n 1 "${LSK_DEMO_PASSWORD_FILE:-$HOME/.lsk-config/gcp-demo-password.txt}" 2>/dev/null | tr -d '\r')"
# Isolate from the protected local configuration and from any real plan artifacts.
export LSK_CONFIG_DIR="$scratch/no-config" LSK_PLANS_DIR="$scratch/plans" LSK_GCP_PROJECT_ID="test-project"
export LSK_ENV=development

fail=0
pass() { echo "PASS  $*"; }
bad()  { echo "FAIL  $*"; fail=$((fail + 1)); }

for f in scripts/gcp/*.sh scripts/gcp/tests/*.sh; do
  bash -n "$f" 2>/dev/null && continue
  bad "syntax: $f"
done
pass "bash syntax for all GCP scripts"

# Teardown must refuse without the approval token that matches the reviewed destruction plan.
if out="$(LSK_APPROVED_DESTROY=wrong-token bash scripts/gcp/teardown.sh destroy 2>&1)"; then
  bad "teardown accepted a wrong approval token"
elif grep -q 'does not match the reviewed destruction plan' <<<"$out"; then
  pass "teardown refuses a wrong approval token"
else
  bad "teardown refused for another reason: $out"
fi

# Teardown must refuse production, and the refusal must be the production check.
if out="$(LSK_ENV=production bash scripts/gcp/teardown.sh plan 2>&1)"; then
  bad "teardown ran for production"
elif grep -q 'development environment only' <<<"$out"; then
  pass "teardown refuses production"
else
  bad "teardown refused for another reason: $out"
fi

# Start must refuse an unknown resume step.
if bash scripts/gcp/deploy.sh start --from no-such-step >/dev/null 2>&1; then
  bad "start accepted an unknown step"
else
  pass "start refuses an unknown step"
fi

# No project identifier and no literal password in committed scripts or docs.
# Tracked files only: local, git-ignored configuration legitimately holds the project identifier. Fixed-string search.
leaks=""
for value in "$real_project" "$real_password"; do
  [[ -n "$value" ]] || { bad "cannot run the literal check: value not available from protected configuration"; continue; }
  if git grep -F -l -e "$value" -- scripts/gcp docs/gcp deployment/gcp infrastructure/gcp CLOUD_DEPLOYMENT_GUIDE.md >>"$scratch/hits" 2>/dev/null; then
    leaks="yes"
  fi
done
if [[ -n "$leaks" ]]; then
  bad "identifier or password literal found in tracked files: $(sort -u "$scratch/hits" | tr '\n' ' ')"
else
  pass "no project identifier or password literal in tracked scripts and docs"
fi

if (( fail == 0 )); then echo "all workflow guard tests passed"; else echo "$fail test(s) failed"; exit 1; fi
