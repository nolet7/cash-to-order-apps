"""Runtime configuration from environment variables. Secrets are never given defaults, except the documented
development-only demo password, which is only used to seed demo accounts."""
import os
from dataclasses import dataclass
from pathlib import Path


def _flag(name: str, default: str) -> bool:
    return os.environ.get(name, default).strip().lower() in {"1", "true", "yes"}


@dataclass(frozen=True)
class Settings:
    database_url: str
    jwt_issuer: str = "lsk-analytics"
    jwt_audience: str = "lsk-analytics"
    signing_key_path: Path = Path("/data/keys/analytics-signing.pem")
    data_dir: Path = Path("/data/lake")
    token_ttl_seconds: int = 900
    run_migrations: bool = True
    build_on_start: bool = True
    seed_tenant: str = "lsk-us"
    demo_password: str = "dev-only-password"
    webhook_dispatch: bool = True

    @classmethod
    def from_env(cls) -> "Settings":
        return cls(
            database_url=os.environ["DATABASE_URL"],
            jwt_issuer=os.environ.get("JWT_ISSUER", "lsk-analytics"),
            jwt_audience=os.environ.get("JWT_AUDIENCE", "lsk-analytics"),
            signing_key_path=Path(os.environ.get("SIGNING_KEY_PATH", "/data/keys/analytics-signing.pem")),
            data_dir=Path(os.environ.get("DATA_DIR", "/data/lake")),
            token_ttl_seconds=int(os.environ.get("TOKEN_TTL_SECONDS", "900")),
            run_migrations=_flag("RUN_MIGRATIONS", "true"),
            build_on_start=_flag("BUILD_ON_START", "true"),
            seed_tenant=os.environ.get("SEED_TENANT", "lsk-us"),
            demo_password=os.environ.get("DEMO_PASSWORD", "dev-only-password"),
            webhook_dispatch=_flag("WEBHOOK_DISPATCH", "true"),
        )
