"""refresh_tokens table for JWT refresh-token rotation

Revision ID: 0010
Revises: 0009
Create Date: 2026-11-19

ADDED (Story 5, Sub-Issue 5.2 - JWT Authentication & Token Lifecycle Service):
  - refresh_tokens: id UUID (= the refresh JWT's jti claim), user_id
    (-> users ON DELETE CASCADE, indexed), issued_at, expires_at,
    revoked_at (NULL = usable), replaced_by_id (-> refresh_tokens
    ON DELETE SET NULL; set when the token is rotated), user_agent,
    ip_address.
  - CHECKs: expires_at > issued_at; revoked_at (if set) >= issued_at.
"""
from alembic import op
import sqlalchemy as sa

revision = "0010"
down_revision = "0009"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "refresh_tokens",
        sa.Column("id", sa.Uuid, primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("user_id", sa.Uuid, sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("issued_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "replaced_by_id", sa.Uuid,
            sa.ForeignKey("refresh_tokens.id", ondelete="SET NULL"), nullable=True,
        ),
        sa.Column("user_agent", sa.String(255), nullable=True),
        sa.Column("ip_address", sa.String(45), nullable=True),
        sa.CheckConstraint("expires_at > issued_at", name="ck_refresh_tokens_expires_after_issued"),
        sa.CheckConstraint(
            "revoked_at IS NULL OR revoked_at >= issued_at",
            name="ck_refresh_tokens_revoked_after_issued",
        ),
    )
    op.create_index("ix_refresh_tokens_user_id", "refresh_tokens", ["user_id"])


def downgrade() -> None:
    op.drop_index("ix_refresh_tokens_user_id", table_name="refresh_tokens")
    op.drop_table("refresh_tokens")
