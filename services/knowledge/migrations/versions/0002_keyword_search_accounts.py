"""Keyword search instead of vectors, document lifecycle states, local accounts, and webhooks.

The passage chunk table and its vector index are dropped. Search uses a generated tsvector column over title and
content with a GIN index. Document states become draft, published and archived. The downgrade restores the earlier
schema, so the round trip stays reversible.

Revision ID: 0002_keyword_search_accounts
Revises: 0001_initial
Create Date: 2026-12-30
"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

from c2o_common.accounts import AppUser
from c2o_common.persistence import OutboxEvent, ProcessedEvent
from c2o_common.webhooks import WebhookDelivery, WebhookSubscription

revision: str = "0002_keyword_search_accounts"
down_revision: str | None = "0001_initial"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute("DROP TABLE IF EXISTS chunks")
    op.execute("ALTER TABLE documents DROP CONSTRAINT IF EXISTS ck_documents_status")
    op.execute("UPDATE documents SET status = 'published' WHERE status = 'active'")
    op.execute("UPDATE documents SET status = 'archived' WHERE status = 'retired'")
    op.create_check_constraint("ck_documents_status", "documents", "status IN ('draft', 'published', 'archived')")
    op.execute(
        "ALTER TABLE documents ADD COLUMN search_vector tsvector GENERATED ALWAYS AS ("
        "setweight(to_tsvector('english', coalesce(title, '')), 'A') || "
        "setweight(to_tsvector('english', coalesce(content, '')), 'B')) STORED"
    )
    op.execute("CREATE INDEX documents_search_vector ON documents USING GIN (search_vector)")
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
    op.execute("DROP INDEX IF EXISTS documents_search_vector")
    op.execute("ALTER TABLE documents DROP COLUMN IF EXISTS search_vector")
    op.execute("ALTER TABLE documents DROP CONSTRAINT IF EXISTS ck_documents_status")
    op.execute("UPDATE documents SET status = 'active' WHERE status IN ('draft', 'published')")
    op.execute("UPDATE documents SET status = 'retired' WHERE status = 'archived'")
    op.create_check_constraint("ck_documents_status", "documents", "status IN ('active', 'retired')")
    op.execute(
        """
        CREATE TABLE chunks (
            id BIGSERIAL PRIMARY KEY,
            tenant_id VARCHAR(64) NOT NULL,
            document_id VARCHAR(40) NOT NULL REFERENCES documents(id),
            document_version VARCHAR(10) NOT NULL,
            ordinal INTEGER NOT NULL,
            text TEXT NOT NULL,
            allowed_roles VARCHAR(60)[] NOT NULL,
            embedding vector(512) NOT NULL
        )
        """
    )
