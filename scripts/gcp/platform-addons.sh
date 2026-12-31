#!/usr/bin/env bash
# Install the add-ons the applications depend on that GKE does not provide: External Secrets Operator (reads Secret
# Manager through Workload Identity) and its ClusterSecretStore. GKE already provides the Ingress controller and
# metrics-server. Stops on failure.
# Usage: LSK_CLUSTER=<name> LSK_LOCATION=<zone-or-region> LSK_GCP_PROJECT_ID=<id> scripts/gcp/platform-addons.sh <development|production>
set -euo pipefail

env_name="${1:?usage: platform-addons.sh <development|production>}"
: "${LSK_CLUSTER:?cluster name required}"
: "${LSK_LOCATION:?cluster location (zone or region) required}"
: "${LSK_GCP_PROJECT_ID:?project ID required}"
root="infrastructure/gcp/environments/${env_name}"
eso_email="$(jq -r '.external_secrets_service_account.value' "${root}/outputs.json")"
[[ -n "$eso_email" && "$eso_email" != "null" ]] || { echo "missing external_secrets_service_account output" >&2; exit 1; }

helm repo add external-secrets https://charts.external-secrets.io --force-update
helm repo update

values="$(mktemp)"
trap 'rm -f "$values"' EXIT
cat > "$values" <<EOF
serviceAccount:
  name: external-secrets
  annotations:
    iam.gke.io/gcp-service-account: "${eso_email}"
installCRDs: true
EOF

helm upgrade --install external-secrets external-secrets/external-secrets \
  --namespace external-secrets --create-namespace --version 0.10.4 -f "$values" --wait --timeout 10m

cat <<EOF | kubectl apply -f -
apiVersion: external-secrets.io/v1beta1
kind: ClusterSecretStore
metadata:
  name: gcp-secret-manager
spec:
  provider:
    gcpsm:
      projectID: ${LSK_GCP_PROJECT_ID}
      auth:
        workloadIdentity:
          clusterLocation: ${LSK_LOCATION}
          clusterName: ${LSK_CLUSTER}
          serviceAccountRef:
            name: external-secrets
            namespace: external-secrets
EOF
echo "add-ons installed. Workload Identity bindings are created by Terraform (module iam)."
