#!/usr/bin/env bash
# Administrator bootstrap: create the twelve project-specific roles with reviewed trust policies, boundaries and allowlisted
# policies. Option B of docs/aws/IAM_RECOMMENDATION_BCD.md. Git Bash / UCRT64 compatible. Idempotent.
#
# DRY RUN BY DEFAULT: validates every policy with IAM Access Analyzer, renders the documents to a protected folder outside the
# repository, and prints every IAM call it would make. Nothing is created or changed without --apply.
#
# Safety:
#   - Every trust policy and boundary must pass Access Analyzer with no ERROR findings before any change is made.
#   - An existing role is never modified. If it exists with a different trust policy or boundary, the script stops.
#   - Only names prefixed lsk-development- are touched. Nothing else in the account is read or changed.
#   - Creates no access keys and no users. Does not change organization policies.
#   - The node-role boundary is OFF unless LSK_NODE_BOUNDARY=on (it requires the live verification in
#     docs/aws/NODE_BOUNDARY_VERIFICATION.md first).
#
# Usage:  LSK_AWS_ACCOUNT_ID=<account> infrastructure/aws/bootstrap-iam/admin-create-project-roles.sh            (dry run)
#         LSK_AWS_ACCOUNT_ID=<account> infrastructure/aws/bootstrap-iam/admin-create-project-roles.sh --apply    (after approval)
set -euo pipefail

: "${LSK_AWS_ACCOUNT_ID:?set LSK_AWS_ACCOUNT_ID from local configuration (not committed)}"
REGION="${LSK_AWS_REGION:-us-east-2}"
MODE="${1:-dry-run}"
NODE_BOUNDARY="${LSK_NODE_BOUNDARY:-off}"
HERE="$(cd "$(dirname "$0")" && pwd)"
ADMIN="$HERE/admin"
OUT="${LSK_IAM_ADMIN_OUT:-$HOME/.lsk-config/iam-admin}"
ACC="$LSK_AWS_ACCOUNT_ID"

wpath() { cygpath -m "$1" 2>/dev/null || printf '%s' "$1"; }
die() { echo "STOP: $*" >&2; exit 1; }

caller="$(aws sts get-caller-identity --query Account --output text)"
[[ "$caller" == "$ACC" ]] || die "caller account ($caller) is not $ACC"
echo "caller account verified; mode: $MODE; node boundary: $NODE_BOUNDARY"

mkdir -p "$OUT"; chmod 700 "$OUT" 2>/dev/null || true
render() { # source target
  sed -e "s/__ACCOUNT_ID__/$ACC/g" -e "s/__REGION__/$REGION/g" "$1" > "$2"
}
render_bucket() { # source target bucket
  sed -e "s/__ACCOUNT_ID__/$ACC/g" -e "s/__REGION__/$REGION/g" -e "s/__BUCKET__/$3/g" "$1" > "$2"
}

# Render every document once; the rest of the script reads only the rendered copies.
render "$ADMIN/trust-pod-identity.json" "$OUT/trust-pod-identity.json"
render "$ADMIN/trust-eks-cluster.json" "$OUT/trust-eks-cluster.json"
render "$ADMIN/trust-eks-nodes.json" "$OUT/trust-eks-nodes.json"
render "$ADMIN/eks-cluster-boundary.json" "$OUT/eks-cluster-boundary.json"
render "$HERE/role-boundary-policy.json" "$OUT/role-boundary-policy.json"
render "$ADMIN/lb-controller-inline.json" "$OUT/lb-controller-inline.json"
render "$ADMIN/external-secrets-inline.json" "$OUT/external-secrets-inline.json"
if [[ "$NODE_BOUNDARY" == "on" ]]; then render "$ADMIN/eks-node-boundary.json" "$OUT/eks-node-boundary.json"; fi

# Access Analyzer validation. Trust policies have no Resource element, so a validation-only copy adds the role as Resource.
validate_identity() {
  local f="$1" n
  n="$(aws accessanalyzer validate-policy --policy-type IDENTITY_POLICY --policy-document "file://$(wpath "$f")" --locale EN \
        --query 'length(findings[?findingType==`ERROR`])' --output text)"
  [[ "$n" == "0" ]] || die "Access Analyzer reports $n ERROR finding(s) for $(basename "$f")"
  echo "validated (identity, no errors): $(basename "$f")"
}
validate_trust() {
  local f="$1" tmp
  tmp="$OUT/validate-$(basename "$f")"
  python3 -c "import json,sys; d=json.load(open(sys.argv[1])); [s.__setitem__('Resource', 'arn:aws:iam::$ACC:role/validation-only') for s in d['Statement']]; json.dump(d,open(sys.argv[2],'w'))" "$f" "$tmp"
  local n
  n="$(aws accessanalyzer validate-policy --policy-type RESOURCE_POLICY --policy-document "file://$(wpath "$tmp")" --locale EN \
        --query 'length(findings[?findingType==`ERROR`])' --output text)"
  [[ "$n" == "0" ]] || die "Access Analyzer reports $n ERROR finding(s) for trust $(basename "$f")"
  echo "validated (trust, no errors): $(basename "$f")"
}
validate_trust "$OUT/trust-pod-identity.json"
validate_trust "$OUT/trust-eks-cluster.json"
validate_trust "$OUT/trust-eks-nodes.json"
validate_identity "$OUT/eks-cluster-boundary.json"
validate_identity "$OUT/role-boundary-policy.json"
validate_identity "$OUT/lb-controller-inline.json"
validate_identity "$OUT/external-secrets-inline.json"
if [[ "$NODE_BOUNDARY" == "on" ]]; then validate_identity "$OUT/eks-node-boundary.json"; fi
for purpose in knowledge crm-attachments analytics edi-archive tms-documents; do
  render_bucket "$HERE/admin/object-storage-inline.json" "$OUT/object-storage-$purpose.json" "lsk-development-$purpose"
  validate_identity "$OUT/object-storage-$purpose.json"
done

run() { if [[ "$MODE" == "--apply" ]]; then "$@"; else echo "DRY-RUN: $*"; fi; }

ensure_policy() { # name document-file -> prints ARN
  local name="$1" file="$2" arn="arn:aws:iam::$ACC:policy/$1"
  if aws iam get-policy --policy-arn "$arn" >/dev/null 2>&1; then
    echo "exists, not changed: policy $name"
  else
    run aws iam create-policy --policy-name "$name" --policy-document "file://$(wpath "$file")" --tags Key=project,Value=lsk
  fi
}

ensure_policy lsk-development-role-boundary "$OUT/role-boundary-policy.json"
ensure_policy lsk-development-eks-cluster-boundary "$OUT/eks-cluster-boundary.json"
NODE_BOUNDARY_ARN=""
if [[ "$NODE_BOUNDARY" == "on" ]]; then
  ensure_policy lsk-development-eks-node-boundary "$OUT/eks-node-boundary.json"
  NODE_BOUNDARY_ARN="arn:aws:iam::$ACC:policy/lsk-development-eks-node-boundary"
fi

# Compare an existing role's trust policy and boundary with the reviewed ones. Mismatch stops the script; nothing is changed.
check_existing() { # role trust-file expected-boundary-arn-or-empty
  local role="$1" trust="$2" bnd="$3" live_trust live_bnd
  live_trust="$(aws iam get-role --role-name "$role" --query 'Role.AssumeRolePolicyDocument' --output json)"
  python3 - "$trust" "$live_trust" <<'EOF' || die "role $role exists with a different trust policy; not modified"
import json,sys
want=json.load(open(sys.argv[1])); have=json.loads(sys.argv[2])
def norm(d): return json.dumps(sorted([json.dumps(s,sort_keys=True) for s in d["Statement"]]))
sys.exit(0 if norm(want)==norm(have) else 1)
EOF
  live_bnd="$(aws iam get-role --role-name "$role" --query 'Role.PermissionsBoundary.PermissionsBoundaryArn' --output text)"
  [[ "$live_bnd" == "None" ]] && live_bnd=""
  [[ "$live_bnd" == "$bnd" ]] || die "role $role has boundary '${live_bnd:-none}', expected '${bnd:-none}'; not modified"
  echo "exists and matches reviewed trust and boundary: $role"
}

ensure_role() { # name trust-file boundary-arn-or-empty
  local name="$1" trust="$2" bnd="$3"
  if aws iam get-role --role-name "$name" >/dev/null 2>&1; then
    check_existing "$name" "$trust" "$bnd"
  else
    local args=(--role-name "$name" --assume-role-policy-document "file://$(wpath "$trust")" --tags Key=project,Value=lsk --max-session-duration 3600)
    [[ -n "$bnd" ]] && args+=(--permissions-boundary "$bnd")
    run aws iam create-role "${args[@]}"
  fi
}

attach_managed() { # role policy-arn
  run aws iam attach-role-policy --role-name "$1" --policy-arn "$2"
}

put_inline() { # role policy-name document-file
  run aws iam put-role-policy --role-name "$1" --policy-name "$2" --policy-document "file://$(wpath "$3")"
}

B="arn:aws:iam::$ACC:policy/lsk-development-role-boundary"
CB="arn:aws:iam::$ACC:policy/lsk-development-eks-cluster-boundary"

# Pod roles: one per application. Object-storage policy only where the application has a bucket.
declare -A BUCKET_FOR=( [knowledge]=knowledge [crm]=crm-attachments [analytics]=analytics [edi]=edi-archive [tms]=tms-documents )
for app in erp wms tms crm knowledge analytics edi; do
  role="lsk-development-$app-pod"
  ensure_role "$role" "$OUT/trust-pod-identity.json" "$B"
  if [[ -n "${BUCKET_FOR[$app]:-}" ]]; then
    put_inline "$role" object-storage "$OUT/object-storage-${BUCKET_FOR[$app]}.json"
  fi
done

ensure_role lsk-development-aws-lb-controller "$OUT/trust-pod-identity.json" "$B"
put_inline lsk-development-aws-lb-controller load-balancer-controller "$OUT/lb-controller-inline.json"

ensure_role lsk-development-external-secrets "$OUT/trust-pod-identity.json" "$B"
put_inline lsk-development-external-secrets read-project-secrets "$OUT/external-secrets-inline.json"

ensure_role lsk-development-ebs-csi "$OUT/trust-pod-identity.json" "$B"
attach_managed lsk-development-ebs-csi arn:aws:iam::aws:policy/service-role/AmazonEBSCSIDriverPolicy

ensure_role lsk-development-eks-cluster "$OUT/trust-eks-cluster.json" "$CB"
attach_managed lsk-development-eks-cluster arn:aws:iam::aws:policy/AmazonEKSClusterPolicy

ensure_role lsk-development-eks-nodes "$OUT/trust-eks-nodes.json" "$NODE_BOUNDARY_ARN"
attach_managed lsk-development-eks-nodes arn:aws:iam::aws:policy/AmazonEKSWorkerNodePolicy
attach_managed lsk-development-eks-nodes arn:aws:iam::aws:policy/AmazonEKS_CNI_Policy
attach_managed lsk-development-eks-nodes arn:aws:iam::aws:policy/AmazonEC2ContainerRegistryReadOnly

if [[ "$MODE" != "--apply" ]]; then
  echo "dry run complete. Nothing was changed. Rendered documents: $OUT"
else
  echo "administrator bootstrap applied: twelve roles (or the existing matching roles). Next: verify with the deployment identity."
fi
