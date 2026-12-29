"""Validate the IAM policy templates: JSON syntax, placeholders rendered, and the managed-policy size limit.

Run inside python:3.12-slim (see verify-policies.sh). Reads templates only; writes nothing.
"""

import json
import pathlib
import sys

LIMIT = 6144  # IAM managed policy limit, counted without whitespace
HERE = pathlib.Path(__file__).parent
PLACEHOLDER_ACCOUNT = "123456789012"
PLACEHOLDER_REGION = "us-east-2"

files = [
    "trust-policy.json",
    "assume-role-policy.json",
    "deployment-policy.json",
    "deployment-policy-data.json",
    "deployment-policy-iam.json",
    "role-boundary-policy.json",
]

failed = False
for name in files:
    text = (HERE / name).read_text(encoding="utf-8")
    rendered = text.replace("__ACCOUNT_ID__", PLACEHOLDER_ACCOUNT).replace("__REGION__", PLACEHOLDER_REGION)
    try:
        json.loads(rendered)
    except json.JSONDecodeError as exc:
        print(f"FAIL {name}: invalid JSON: {exc}")
        failed = True
        continue
    size = len("".join(rendered.split()))
    status = "ok" if size <= LIMIT else "OVER LIMIT"
    if size > LIMIT:
        failed = True
    print(f"{status:10} {name:28} {size:6} non-whitespace characters (limit {LIMIT})")

if failed:
    sys.exit(1)
print("all policy templates are valid JSON and within the managed-policy size limit")
