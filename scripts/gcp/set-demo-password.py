"""Set the demo administrator's password in this application's database, using the application's own hashing.

Runs inside an application container (it imports c2o_common). The new password arrives on stdin, one line, and is never
written to disk or to logs. Only the existing demo user (default ada.admin) is updated. No user is created or deleted, and
no other row is touched. The hash is verified against the password before it is written.
"""

import asyncio
import os
import sys

import asyncpg
from c2o_common.local_auth import hash_password, verify_password

USERNAME = os.environ.get("DEMO_USERNAME", "ada.admin")


async def main() -> None:
    password = sys.stdin.readline().rstrip("\n")
    if not password:
        sys.exit("no password on stdin")
    # The application URL carries ?ssl=require. asyncpg rejects that query parameter as a connection setting, so the
    # query is removed and TLS is requested explicitly (TLS stays required).
    raw = os.environ["DATABASE_URL"].replace("postgresql+asyncpg://", "postgresql://").split("?", 1)[0]
    digest = hash_password(password)
    if not verify_password(password, digest):
        sys.exit("internal check failed: the new hash does not verify")
    conn = await asyncpg.connect(raw, ssl="require")
    try:
        result = await conn.execute(
            "UPDATE app_users SET password_hash = $1 WHERE username = $2", digest, USERNAME
        )
    finally:
        await conn.close()
    updated = int(result.split()[-1])
    if updated != 1:
        sys.exit(f"expected to update exactly one user, updated {updated}")
    print(f"demo password set for {USERNAME}")


asyncio.run(main())
