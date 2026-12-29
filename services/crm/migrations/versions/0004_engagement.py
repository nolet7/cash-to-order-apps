"""Sales opportunities and case attachments (attachment content is stored in PostgreSQL; see the requirements trace).

Revision ID: 0004_engagement
Revises: 0003_audit_credentials
Create Date: 2026-12-31
"""
from collections.abc import Sequence

from alembic import op

from crm.engagement_models import ENGAGEMENT_TABLES

revision: str = "0004_engagement"
down_revision: str | None = "0003_audit_credentials"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    bind = op.get_bind()
    for table in ENGAGEMENT_TABLES:
        table.__table__.create(bind=bind, checkfirst=True)


def downgrade() -> None:
    bind = op.get_bind()
    for table in reversed(ENGAGEMENT_TABLES):
        table.__table__.drop(bind=bind, checkfirst=True)
