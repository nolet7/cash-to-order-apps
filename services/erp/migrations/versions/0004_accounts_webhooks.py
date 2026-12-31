"""Local accounts, outbound webhook tables, and credit notes without a link to another system.

The credit-note compensation link becomes a free-text external_reference, and each credit note gets an
Idempotency-Key. The unique key is added after existing rows are backfilled.

Revision ID: 0004_accounts_webhooks
Revises: 0003_credit_notes
Create Date: 2026-12-30
"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

from c2o_common.accounts import AppUser
from c2o_common.webhooks import WebhookDelivery, WebhookSubscription

revision: str = "0004_accounts_webhooks"
down_revision: str | None = "0003_credit_notes"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute("ALTER TABLE credit_notes DROP CONSTRAINT IF EXISTS uq_credit_note_compensation")
    op.alter_column("credit_notes", "compensation_request_id", new_column_name="external_reference",
                    existing_type=sa.String(40), type_=sa.String(120), nullable=True)
    op.add_column("credit_notes", sa.Column("idempotency_key", sa.String(200), nullable=True))
    op.execute("UPDATE credit_notes SET idempotency_key = 'legacy-' || id WHERE idempotency_key IS NULL")
    op.alter_column("credit_notes", "idempotency_key", nullable=False)
    op.create_unique_constraint("uq_credit_note_idempotency", "credit_notes", ["tenant_id", "idempotency_key"])
    bind = op.get_bind()
    AppUser.__table__.create(bind=bind, checkfirst=True)
    WebhookSubscription.__table__.create(bind=bind, checkfirst=True)
    WebhookDelivery.__table__.create(bind=bind, checkfirst=True)


def downgrade() -> None:
    bind = op.get_bind()
    WebhookDelivery.__table__.drop(bind=bind, checkfirst=True)
    WebhookSubscription.__table__.drop(bind=bind, checkfirst=True)
    AppUser.__table__.drop(bind=bind, checkfirst=True)
    op.drop_constraint("uq_credit_note_idempotency", "credit_notes", type_="unique")
    op.drop_column("credit_notes", "idempotency_key")
    op.alter_column("credit_notes", "external_reference", new_column_name="compensation_request_id",
                    existing_type=sa.String(120), type_=sa.String(40), nullable=False)
    op.create_unique_constraint("uq_credit_note_compensation", "credit_notes", ["tenant_id", "compensation_request_id"])
