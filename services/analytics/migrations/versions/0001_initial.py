"""Analytics schema: dataset registry, job history, model registry, prediction history, and the outbox, accounts and
webhook tables shared with every application.

Revision ID: 0001_initial
Revises:
Create Date: 2026-12-30
"""
from collections.abc import Sequence

from alembic import op

from analytics.models import DatasetRecord, JobRecord, ModelVersion, PredictionRecord
from c2o_common.accounts import AppUser
from c2o_common.persistence import OutboxEvent, ProcessedEvent
from c2o_common.webhooks import WebhookDelivery, WebhookSubscription

revision: str = "0001_initial"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

TABLES = (DatasetRecord, JobRecord, ModelVersion, PredictionRecord, OutboxEvent, ProcessedEvent, AppUser,
          WebhookSubscription, WebhookDelivery)


def upgrade() -> None:
    bind = op.get_bind()
    for table in TABLES:
        table.__table__.create(bind=bind, checkfirst=True)


def downgrade() -> None:
    bind = op.get_bind()
    for table in reversed(TABLES):
        table.__table__.drop(bind=bind, checkfirst=True)
