"""Outbox, local accounts and outbound webhook tables. The EDI no longer depends on other applications, so it has
no processed-event consumer state beyond the outbox bookkeeping used for its own webhook deliveries.

Revision ID: 0002_accounts_webhooks
Revises: 0001_initial
Create Date: 2026-12-30
"""
from collections.abc import Sequence

from alembic import op

from c2o_common.accounts import AppUser
from c2o_common.persistence import OutboxEvent, ProcessedEvent
from c2o_common.webhooks import WebhookDelivery, WebhookSubscription

revision: str = "0002_accounts_webhooks"
down_revision: str | None = "0001_initial"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    bind = op.get_bind()
    OutboxEvent.__table__.create(bind=bind, checkfirst=True)
    ProcessedEvent.__table__.create(bind=bind, checkfirst=True)
    AppUser.__table__.create(bind=bind, checkfirst=True)
    WebhookSubscription.__table__.create(bind=bind, checkfirst=True)
    WebhookDelivery.__table__.create(bind=bind, checkfirst=True)


def downgrade() -> None:
    bind = op.get_bind()
    WebhookDelivery.__table__.drop(bind=bind, checkfirst=True)
    WebhookSubscription.__table__.drop(bind=bind, checkfirst=True)
    AppUser.__table__.drop(bind=bind, checkfirst=True)
    ProcessedEvent.__table__.drop(bind=bind, checkfirst=True)
    OutboxEvent.__table__.drop(bind=bind, checkfirst=True)
