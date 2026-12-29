"""Give every exception already recorded on a shipment one history row.

Exceptions were stored on the shipment before the history table existed. This runs once per database. Rows that are
already in the history are left alone, and a shipment that has been delivered or cancelled has its row closed.

Revision ID: 0005_exception_history_backfill
Revises: 0004_exceptions_appointments
Create Date: 2026-12-31
"""
from collections.abc import Sequence

from alembic import op

revision: str = "0005_exception_history_backfill"
down_revision: str | None = "0004_exceptions_appointments"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute(
        """
        INSERT INTO shipment_exceptions
            (tenant_id, shipment_id, exception_type, detail, reported_by, reported_at, status, resolution, resolved_by, resolved_at)
        SELECT s.tenant_id, s.id, s.exception_type, COALESCE(s.exception, s.exception_type), 'migration', COALESCE(s.updated_at, now()),
               CASE WHEN s.status IN ('delivered', 'cancelled') THEN 'resolved' ELSE 'open' END,
               CASE WHEN s.status IN ('delivered', 'cancelled') THEN 'Closed when the shipment was delivered or cancelled.' END,
               CASE WHEN s.status IN ('delivered', 'cancelled') THEN 'migration' END,
               CASE WHEN s.status IN ('delivered', 'cancelled') THEN COALESCE(s.updated_at, now()) END
        FROM shipments s
        WHERE s.exception_type IS NOT NULL
          AND NOT EXISTS (SELECT 1 FROM shipment_exceptions e WHERE e.shipment_id = s.id)
        """
    )


def downgrade() -> None:
    op.execute("DELETE FROM shipment_exceptions WHERE reported_by = 'migration'")
