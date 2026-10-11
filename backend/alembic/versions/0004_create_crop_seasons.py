"""create crop_seasons table with one-active-season-per-field partial unique index

Revision ID: 0004
Revises: 0003
Create Date: 2026-10-09

ADDED (Story 12, Sub-Issue 12.1):
  - crop_seasons table: field_id (FK -> fields.field_id), crop_type,
    planting_date, expected_harvest_date, status, created_at, updated_at.
  - CHECK constraints: status IN (planned, active, completed, cancelled) and
    expected_harvest_date > planting_date.
  - ux_crop_seasons_one_active_per_field: UNIQUE (field_id) WHERE
    status = 'active', so a field can never have two active seasons.
  - ix_crop_seasons_field_planting_desc: (field_id, planting_date DESC) for
    per-field season history.
"""
from alembic import op
import sqlalchemy as sa

revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "crop_seasons",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("field_id", sa.String, sa.ForeignKey("fields.field_id"), nullable=False),
        sa.Column("crop_type", sa.String, nullable=False),
        sa.Column("planting_date", sa.Date, nullable=False),
        sa.Column("expected_harvest_date", sa.Date, nullable=False),
        sa.Column("status", sa.String, nullable=False, server_default="planned"),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.CheckConstraint(
            "status IN ('planned', 'active', 'completed', 'cancelled')",
            name="ck_crop_seasons_status",
        ),
        sa.CheckConstraint(
            "expected_harvest_date > planting_date",
            name="ck_crop_seasons_harvest_after_planting",
        ),
    )
    op.create_index("ix_crop_seasons_id", "crop_seasons", ["id"])
    op.create_index(
        "ux_crop_seasons_one_active_per_field",
        "crop_seasons",
        ["field_id"],
        unique=True,
        postgresql_where=sa.text("status = 'active'"),
    )
    op.execute(
        """
        CREATE INDEX ix_crop_seasons_field_planting_desc
        ON crop_seasons (field_id, planting_date DESC)
        """
    )


def downgrade() -> None:
    op.drop_index("ix_crop_seasons_field_planting_desc", table_name="crop_seasons")
    op.drop_index("ux_crop_seasons_one_active_per_field", table_name="crop_seasons")
    op.drop_index("ix_crop_seasons_id", table_name="crop_seasons")
    op.drop_table("crop_seasons")
