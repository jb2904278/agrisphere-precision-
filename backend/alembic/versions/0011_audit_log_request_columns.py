"""audit_logs: http_method, endpoint, status_code

Revision ID: 0011
Revises: 0010
Create Date: 2026-11-19

ADDED (Story 5, Sub-Issue 5.3 - RBAC Guard Dependencies & Audit Logging Middleware):
  - audit_logs.http_method VARCHAR(10), endpoint VARCHAR(255) (route
    template) and status_code INTEGER, all nullable, filled by the audit
    middleware.
  - Index ix_audit_logs_endpoint_created_desc on (endpoint, created_at DESC).
  The append-only trigger from 0009 only blocks row UPDATE/DELETE/TRUNCATE,
  so adding columns is allowed.
"""
from alembic import op
import sqlalchemy as sa

revision = "0011"
down_revision = "0010"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("audit_logs", sa.Column("http_method", sa.String(10), nullable=True))
    op.add_column("audit_logs", sa.Column("endpoint", sa.String(255), nullable=True))
    op.add_column("audit_logs", sa.Column("status_code", sa.Integer, nullable=True))
    op.execute("CREATE INDEX ix_audit_logs_endpoint_created_desc ON audit_logs (endpoint, created_at DESC)")


def downgrade() -> None:
    op.drop_index("ix_audit_logs_endpoint_created_desc", table_name="audit_logs")
    op.drop_column("audit_logs", "status_code")
    op.drop_column("audit_logs", "endpoint")
    op.drop_column("audit_logs", "http_method")
