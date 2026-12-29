"""Local accounts and outbound webhook tables. The ERP status copied at release is dropped: the warehouse no
longer reads the ERP, so it has no ERP status to record.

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
    op.drop_column("fulfilment_orders", "erp_status_at_release")
    bind = op.get_bind()
    AppUser.__table__.create(bind=bind, checkfirst=True)
    WebhookSubscription.__table__.create(bind=bind, checkfirst=True)
    WebhookDelivery.__table__.create(bind=bind, checkfirst=True)


def downgrade() -> None:
    bind = op.get_bind()
    WebhookDelivery.__table__.drop(bind=bind, checkfirst=True)
    WebhookSubscription.__table__.drop(bind=bind, checkfirst=True)
    AppUser.__table__.drop(bind=bind, checkfirst=True)
    op.add_column("fulfilment_orders", sa.Column("erp_status_at_release", sa.String(20), nullable=False, server_default="confirmed"))
