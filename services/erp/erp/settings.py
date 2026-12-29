"""Runtime configuration from environment variables. Secrets are never given defaults."""
import os
from dataclasses import dataclass
from datetime import date

from c2o_common.universe import AS_OF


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
    seed_profile: str = "light"
    seed_tenant: str = "lsk-us"
    as_of: date = AS_OF
    kafka_bootstrap: str | None = None
    wms_events_topic: str = "lsk.wms.events"
    crm_events_topic: str = "lsk.crm.events"

    @classmethod
    def from_env(cls) -> "Settings":
        return cls(
            database_url=os.environ["DATABASE_URL"],
            jwt_issuer=os.environ["JWT_ISSUER"],
            jwt_audience=os.environ.get("JWT_AUDIENCE", "lsk-erp"),
            jwks_url=os.environ["JWKS_URL"],
            run_migrations=_flag("RUN_MIGRATIONS", "true"),
            outbox_topic=os.environ.get("OUTBOX_TOPIC", "lsk.erp.events"),
            seed_profile=os.environ.get("SEED_PROFILE", "light"),
            seed_tenant=os.environ.get("SEED_TENANT", "lsk-us"),
            as_of=date.fromisoformat(os.environ.get("ERP_AS_OF", AS_OF.isoformat())),
            kafka_bootstrap=os.environ.get("KAFKA_BOOTSTRAP") or None,
            wms_events_topic=os.environ.get("WMS_EVENTS_TOPIC", "lsk.wms.events"),
            crm_events_topic=os.environ.get("CRM_EVENTS_TOPIC", "lsk.crm.events"),
        )
