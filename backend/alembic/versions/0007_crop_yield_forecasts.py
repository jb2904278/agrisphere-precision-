"""crop yield forecasts table

Revision ID: 0007
Revises: 0006
Create Date: 2026-11-03

Story 7 (ML Crop Yield Prediction & Harvest Maturity Model):
  - Adds crop_yield_forecasts table for storing weekly yield forecasts (t/ha and total field tonnage),
    P10/P50/P90 quantile intervals, and estimated harvest maturity windows.
"""
from alembic import op
import sqlalchemy as sa

revision = "0007"
down_revision = "0006"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "crop_yield_forecasts",
        sa.Column("id", sa.Integer(), primary_key=True, index=True),
        sa.Column("field_id", sa.String(), sa.ForeignKey("fields.field_id"), nullable=False, index=True),
        sa.Column("crop_season_id", sa.Integer(), sa.ForeignKey("crop_seasons.id"), nullable=True),
        sa.Column("forecast_date", sa.DateTime(timezone=True), nullable=False),
        sa.Column("crop_type", sa.String(), nullable=False),
        sa.Column("predicted_yield_t_per_ha", sa.Float(), nullable=False),
        sa.Column("yield_p10_t_per_ha", sa.Float(), nullable=False),
        sa.Column("yield_p50_t_per_ha", sa.Float(), nullable=False),
        sa.Column("yield_p90_t_per_ha", sa.Float(), nullable=False),
        sa.Column("total_tonnage_p10", sa.Float(), nullable=False),
        sa.Column("total_tonnage_p50", sa.Float(), nullable=False),
        sa.Column("total_tonnage_p90", sa.Float(), nullable=False),
        sa.Column("harvest_window_start_date", sa.Date(), nullable=False),
        sa.Column("harvest_window_end_date", sa.Date(), nullable=False),
        sa.Column("estimated_maturity_date", sa.Date(), nullable=False),
        sa.Column("accumulated_gdd", sa.Float(), nullable=False),
        sa.Column("target_maturity_gdd", sa.Float(), nullable=False),
        sa.Column("drought_stress_index", sa.Float(), nullable=False),
        sa.Column("inference_latency_ms", sa.Float(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
    )
    op.create_index(
        "ix_yield_field_date_desc",
        "crop_yield_forecasts",
        ["field_id", sa.text("forecast_date DESC")],
    )


def downgrade() -> None:
    op.drop_index("ix_yield_field_date_desc", table_name="crop_yield_forecasts")
    op.drop_table("crop_yield_forecasts")

