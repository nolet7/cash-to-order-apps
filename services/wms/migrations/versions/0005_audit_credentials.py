"""Scoped API credentials and the application audit trail.

Revision ID: 0005_audit_credentials
Revises: 0004_receipt_reference_unique
"""
from collections.abc import Sequence

from alembic import op

from c2o_common.audit import AuditEvent
from c2o_common.credentials import ApiCredential

revision: str = "0005_audit_credentials"
down_revision: str | None = "0004_receipt_reference_unique"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    bind = op.get_bind()
    ApiCredential.__table__.create(bind=bind, checkfirst=True)
    AuditEvent.__table__.create(bind=bind, checkfirst=True)


def downgrade() -> None:
    bind = op.get_bind()
    AuditEvent.__table__.drop(bind=bind, checkfirst=True)
    ApiCredential.__table__.drop(bind=bind, checkfirst=True)
