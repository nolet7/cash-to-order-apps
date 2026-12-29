"""Departments, effective dates, supersession, approval and original files for controlled documents.

Revision ID: 0004_governance
Revises: 0003_audit_credentials
Create Date: 2026-12-31
"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0004_governance"
down_revision: str | None = "0003_audit_credentials"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.alter_column("documents", "status", existing_type=sa.String(12), type_=sa.String(20), existing_nullable=False)
    op.execute("ALTER TABLE documents DROP CONSTRAINT IF EXISTS ck_documents_status")
    op.create_check_constraint("ck_documents_status", "documents", "status IN ('draft', 'pending_approval', 'published', 'archived')")
    op.add_column("documents", sa.Column("department", sa.String(60), nullable=False, server_default="General"))
    op.add_column("documents", sa.Column("effective_from", sa.Date(), nullable=True))
    op.add_column("documents", sa.Column("effective_until", sa.Date(), nullable=True))
    op.add_column("documents", sa.Column("superseded_by", sa.String(40), nullable=True))
    op.add_column("documents", sa.Column("approval_requested_by", sa.String(120), nullable=True))
    op.add_column("documents", sa.Column("approved_by", sa.String(120), nullable=True))
    op.add_column("documents", sa.Column("approved_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("documents", sa.Column("original_filename", sa.String(160), nullable=True))
    op.add_column("documents", sa.Column("original_content_type", sa.String(80), nullable=True))
    op.add_column("documents", sa.Column("original_size", sa.Integer(), nullable=True))
    op.add_column("documents", sa.Column("original_sha256", sa.String(64), nullable=True))
    op.add_column("documents", sa.Column("original_bytes", sa.LargeBinary(), nullable=True))


def downgrade() -> None:
    for column in ("original_bytes", "original_sha256", "original_size", "original_content_type", "original_filename", "approved_at",
                   "approved_by", "approval_requested_by", "superseded_by", "effective_until", "effective_from", "department"):
        op.drop_column("documents", column)
    op.execute("UPDATE documents SET status = 'draft' WHERE status = 'pending_approval'")
    op.execute("ALTER TABLE documents DROP CONSTRAINT IF EXISTS ck_documents_status")
    op.create_check_constraint("ck_documents_status", "documents", "status IN ('draft', 'published', 'archived')")
    op.alter_column("documents", "status", existing_type=sa.String(20), type_=sa.String(12), existing_nullable=False)
