#!/usr/bin/env bash
# Install the cluster add-ons the applications depend on: AWS Load Balancer Controller (shared ALB), External Secrets
# Operator (reads Secrets Manager), and metrics-server (for the autoscalers). Pinned chart versions. Stops on failure.
# Usage: LSK_CLUSTER=<name> LSK_VPC_ID=<id> scripts/aws/platform-addons.sh
set -euo pipefail

: "${LSK_CLUSTER:?cluster name required}"
: "${LSK_VPC_ID:?VPC id required}"
: "${LSK_AWS_REGION:=us-east-1}"

helm repo add eks https://aws.github.io/eks-charts --force-update
helm repo add external-secrets https://charts.external-secrets.io --force-update
helm repo add metrics-server https://kubernetes-sigs.github.io/metrics-server/ --force-update
helm repo update

helm upgrade --install aws-load-balancer-controller eks/aws-load-balancer-controller \
  --namespace kube-system --version 1.11.0 \
  --set clusterName="${LSK_CLUSTER}" --set region="${LSK_AWS_REGION}" --set vpcId="${LSK_VPC_ID}" \
  --set serviceAccount.create=true --set serviceAccount.name=aws-load-balancer-controller \
  --wait --timeout 10m

helm upgrade --install external-secrets external-secrets/external-secrets \
  --namespace external-secrets --create-namespace --version 0.10.4 --set installCRDs=true --wait --timeout 10m

cat <<EOF | kubectl apply -f -
apiVersion: external-secrets.io/v1beta1
kind: ClusterSecretStore
metadata:
  name: aws-secrets-manager
spec:
  provider:
    aws:
      service: SecretsManager
      region: ${LSK_AWS_REGION}
EOF

helm upgrade --install metrics-server metrics-server/metrics-server --namespace kube-system --wait --timeout 5m
echo "add-ons installed. Pod Identity associations are created by Terraform (module iam)."
