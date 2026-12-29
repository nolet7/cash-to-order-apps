"""Local accounts and outbound webhook tables. Compensation no longer records an ERP credit note: the CRM stops
at the approval decision, so the credit-note and executed-at columns are dropped.

Revision ID: 0002_accounts_webhooks
Revises: 0001_initial
Create Date: 2026-12-30
"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

from c2o_common.accounts import AppUser
from c2o_common.webhooks import WebhookDelivery, WebhookSubscription

revision: str = "0002_accounts_webhooks"
down_revision: str | None = "0001_initial"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.drop_column("compensation_requests", "credit_note_id")
    op.drop_column("compensation_requests", "executed_at")
    bind = op.get_bind()
    AppUser.__table__.create(bind=bind, checkfirst=True)
    WebhookSubscription.__table__.create(bind=bind, checkfirst=True)
    WebhookDelivery.__table__.create(bind=bind, checkfirst=True)


def downgrade() -> None:
    bind = op.get_bind()
    WebhookDelivery.__table__.drop(bind=bind, checkfirst=True)
    WebhookSubscription.__table__.drop(bind=bind, checkfirst=True)
    AppUser.__table__.drop(bind=bind, checkfirst=True)
    op.add_column("compensation_requests", sa.Column("executed_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("compensation_requests", sa.Column("credit_note_id", sa.String(40), nullable=True))
