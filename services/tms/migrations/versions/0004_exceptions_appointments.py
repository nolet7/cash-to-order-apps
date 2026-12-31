"""Exception history, delivery appointments.

Revision ID: 0004_exceptions_appointments
Revises: 0003_audit_credentials
Create Date: 2026-12-31
"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

from tms.ext import EXT_TABLES

revision: str = "0004_exceptions_appointments"
down_revision: str | None = "0003_audit_credentials"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("shipments", sa.Column("appointment_at", sa.DateTime(timezone=True), nullable=True))
    bind = op.get_bind()
    for table in EXT_TABLES:
        table.__table__.create(bind=bind, checkfirst=True)


def downgrade() -> None:
    bind = op.get_bind()
    for table in reversed(EXT_TABLES):
        table.__table__.drop(bind=bind, checkfirst=True)
    op.drop_column("shipments", "appointment_at")
