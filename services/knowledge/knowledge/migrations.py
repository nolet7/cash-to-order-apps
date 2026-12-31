"""Alembic entry points used at startup and by tests. Migrations live in services/knowledge/migrations."""
from pathlib import Path

from alembic import command
from alembic.config import Config

SERVICE_ROOT = Path(__file__).resolve().parent.parent


def alembic_config(database_url: str) -> Config:
    config = Config(str(SERVICE_ROOT / "alembic.ini"))
    config.set_main_option("script_location", str(SERVICE_ROOT / "migrations"))
    config.attributes["database_url"] = database_url
    return config


def run_migrations(database_url: str) -> None:
    command.upgrade(alembic_config(database_url), "head")


def rollback_all(database_url: str) -> None:
    command.downgrade(alembic_config(database_url), "base")
