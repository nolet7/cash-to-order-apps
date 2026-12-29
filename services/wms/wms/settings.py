"""Runtime configuration from environment variables. Secrets are never given defaults, except the documented
development-only demo password, which is only used to seed demo accounts."""
import os
from dataclasses import dataclass
from datetime import date
from pathlib import Path

from c2o_common.universe import AS_OF


def _flag(name: str, default: str) -> bool:
    return os.environ.get(name, default).strip().lower() in {"1", "true", "yes"}


@dataclass(frozen=True)
class Settings:
    database_url: str
    jwt_issuer: str = "lsk-wms"
    jwt_audience: str = "lsk-wms"
    signing_key_path: Path = Path("/data/keys/wms-signing.pem")
    token_ttl_seconds: int = 900
    run_migrations: bool = True
    seed_profile: str = "light"
    seed_tenant: str = "lsk-us"
    demo_password: str = "dev-only-password"
    as_of: date = AS_OF
    webhook_dispatch: bool = True

    @classmethod
    def from_env(cls) -> "Settings":
        return cls(
            database_url=os.environ["DATABASE_URL"],
            jwt_issuer=os.environ.get("JWT_ISSUER", "lsk-wms"),
            jwt_audience=os.environ.get("JWT_AUDIENCE", "lsk-wms"),
            signing_key_path=Path(os.environ.get("SIGNING_KEY_PATH", "/data/keys/wms-signing.pem")),
            token_ttl_seconds=int(os.environ.get("TOKEN_TTL_SECONDS", "900")),
            run_migrations=_flag("RUN_MIGRATIONS", "true"),
            seed_profile=os.environ.get("SEED_PROFILE", "light"),
            seed_tenant=os.environ.get("SEED_TENANT", "lsk-us"),
            demo_password=os.environ.get("DEMO_PASSWORD", "dev-only-password"),
            as_of=date.fromisoformat(os.environ.get("WMS_AS_OF", AS_OF.isoformat())),
            webhook_dispatch=_flag("WEBHOOK_DISPATCH", "true"),
        )
