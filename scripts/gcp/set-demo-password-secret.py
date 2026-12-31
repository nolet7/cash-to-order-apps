"""Print the runtime secret JSON with DEMO_PASSWORD replaced.

Reads the current secret JSON from stdin. The new password comes from the environment variable LSK_NEW_DEMO_PASSWORD.
Every other key (database URL, database user and password) is carried over unchanged.
"""

import json
import os
import sys

data = json.load(sys.stdin)
new = os.environ.get("LSK_NEW_DEMO_PASSWORD", "")
if not new:
    sys.exit("LSK_NEW_DEMO_PASSWORD is not set")
if "DEMO_PASSWORD" not in data:
    sys.exit("current secret has no DEMO_PASSWORD key; refusing to guess its shape")
data["DEMO_PASSWORD"] = new
sys.stdout.write(json.dumps(data))
