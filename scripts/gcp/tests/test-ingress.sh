#!/usr/bin/env bash
# Regression tests for the GCP native Ingress configuration. No cloud access; renders the chart locally.
# Fails if an Ingress would again be created with only spec.ingressClassName (which this cluster ignores),
# if the static-IP or managed-certificate wiring is lost, or if the HTTP load-balancing add-on is disabled in Terraform.
set -euo pipefail

cd "$(dirname "$0")/../../.."
failures=0
check() { # label command...
  local label="$1"; shift
  if "$@" >/dev/null 2>&1; then echo "PASS  $label"; else echo "FAIL  $label"; failures=$((failures + 1)); fi
}

tmp="$(mktemp -d)"
trap 'rm -rf "$tmp"' EXIT

# Values the deploy renders (identity and image are rendered from Terraform outputs by render-values.sh). For tests,
# placeholders with the same shape are used, so the test needs no outputs file.
for app in erp wms tms crm knowledge analytics edi; do
  cat > "$tmp/$app.identity.yaml" <<EOF
serviceAccount:
  annotations:
    iam.gke.io/gcp-service-account: "$app@example-project.iam.gserviceaccount.com"
EOF
  cat > "$tmp/$app.image.yaml" <<EOF
image:
  tag: "test"
EOF
  helm template "$app" deployment/helm/app -n "lsk-$app" -f deployment/helm/apps/$app.yaml \
    -f deployment/gcp/values/common.yaml -f "$tmp/$app.identity.yaml" -f "$tmp/$app.image.yaml" \
    | sed 's/STATIC_IP_NAME/lsk-development-'"$app"'-ingress/' > "$tmp/$app.yaml" 2> "$tmp/$app.err" \
    || { echo "helm template failed for $app"; cat "$tmp/$app.err"; failures=$((failures + 1)); }
done

for app in erp wms tms crm knowledge analytics edi; do
  f="$tmp/$app.yaml"
  # Ingress block only (from its kind line to the next document separator).
  awk '/^---/{ if (inI) exit } /^kind: Ingress$/{ inI=1 } inI { print }' "$f" > "$tmp/$app.ingress"
  check "$app: Ingress carries kubernetes.io/ingress.class: gce" grep -q '^    kubernetes.io/ingress.class: gce$' "$tmp/$app.ingress"
  check "$app: Ingress has no spec.ingressClassName" bash -c "! grep -q 'ingressClassName' '$tmp/$app.ingress'"
  check "$app: Ingress binds its reserved static IP" grep -q "kubernetes.io/ingress.global-static-ip-name: lsk-development-$app-ingress" "$tmp/$app.ingress"
  check "$app: HTTP is refused on the Ingress" grep -q 'kubernetes.io/ingress.allow-http: "false"' "$tmp/$app.ingress"
  check "$app: managed certificate is named for the release" grep -q "networking.gke.io/managed-certificates: \"$app-cert\"" "$tmp/$app.ingress"
  check "$app: ManagedCertificate lists exactly the application host" \
    bash -c "awk '/^kind: ManagedCertificate/{f=1} f && /- \"/{print; exit}' '$f' | grep -q '$app.tech-reliant.com'"
  check "$app: no wildcard host anywhere in the release" bash -c "! grep -q '\"\\*\\.' '$f'"
done

check "Terraform GKE module enables the HTTP load-balancing add-on" \
  bash -c "awk '/addons_config/{a=1} a && /disabled = false/{ok=1} END{exit !ok}' infrastructure/gcp/modules/gke/main.tf"

echo
if [[ $failures -eq 0 ]]; then echo "all GCP ingress regression tests passed"; else echo "$failures GCP ingress regression test(s) failed"; exit 1; fi
