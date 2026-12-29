"""Runtime configuration from environment variables. Secrets are never given defaults."""
import os
from dataclasses import dataclass


def _flag(name: str, default: str) -> bool:
    return os.environ.get(name, default).strip().lower() in {"1", "true", "yes"}


@dataclass(frozen=True)
class Settings:
    database_url: str
    jwt_issuer: str
    jwt_audience: str
    jwks_url: str
    run_migrations: bool = True
    outbox_topic: str = "lsk.erp.events"

    @classmethod
    def from_env(cls) -> "Settings":
        return cls(
            database_url=os.environ["DATABASE_URL"],
            jwt_issuer=os.environ["JWT_ISSUER"],
            jwt_audience=os.environ.get("JWT_AUDIENCE", "lsk-erp"),
            jwks_url=os.environ["JWKS_URL"],
            run_migrations=_flag("RUN_MIGRATIONS", "true"),
            outbox_topic=os.environ.get("OUTBOX_TOPIC", "lsk.erp.events"),
        )
