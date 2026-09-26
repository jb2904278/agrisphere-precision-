"""create fields, weather_forecasts, and irrigation_recommendations tables

Revision ID: 0002
Revises: 0001
Create Date: 2026-09-26

Supports Sub-Issues:
- 3.1: FAO-56 Daily Root-Zone Water Balance Model
- 3.2: ML Irrigation Decision Regressor & Rain-Credit Heuristic
- 3.3: Automated Daily Batch Scoring Cron Pipeline
- 3.4: Recommendation Safety Bounds & Unit Test Engine
"""
from alembic import op
import sqlalchemy as sa

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # 1. fields table
    op.create_table(
        "fields",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("field_id", sa.String, unique=True, nullable=False),
        sa.Column("name", sa.String, nullable=False),
        sa.Column("area_hectares", sa.Float, nullable=False, server_default="1.0"),
        sa.Column("crop_type", sa.String, nullable=False, server_default="corn"),
        sa.Column("growth_stage", sa.String, nullable=False, server_default="mid_season"),
        sa.Column("soil_type", sa.String, nullable=False, server_default="loam"),
        sa.Column("field_capacity", sa.Float, nullable=False, server_default="32.0"),
        sa.Column("wilting_point", sa.Float, nullable=False, server_default="14.0"),
        sa.Column("root_depth_m", sa.Float, nullable=False, server_default="0.6"),
        sa.Column("mad_depletion_fraction", sa.Float, nullable=False, server_default="0.50"),
        sa.Column("irrigation_flow_rate_lph", sa.Float, nullable=False, server_default="25000.0"),
        sa.Column("application_efficiency", sa.Float, nullable=False, server_default="0.90"),
        sa.Column("is_active", sa.Boolean, nullable=False, server_default=sa.true()),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
    )
    op.create_index("ix_fields_field_id", "fields", ["field_id"], unique=True)
    op.create_index("ix_fields_is_active", "fields", ["is_active"])

    # 2. weather_forecasts table
    op.create_table(
        "weather_forecasts",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("field_id", sa.String, nullable=False),
        sa.Column("forecast_date", sa.DateTime(timezone=True), nullable=False),
        sa.Column("et0_mm", sa.Float, nullable=False, server_default="4.5"),
        sa.Column("rainfall_mm_24h", sa.Float, nullable=False, server_default="0.0"),
        sa.Column("rain_prob_24h", sa.Float, nullable=False, server_default="0.0"),
        sa.Column("rainfall_mm_48h", sa.Float, nullable=False, server_default="0.0"),
        sa.Column("rain_prob_48h", sa.Float, nullable=False, server_default="0.0"),
        sa.Column("temperature_c", sa.Float, nullable=True),
        sa.Column("humidity_pct", sa.Float, nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
    )
    op.create_index("ix_weather_forecasts_field_id", "weather_forecasts", ["field_id"])
    op.execute(
        """
        CREATE INDEX ix_weather_field_date_desc
        ON weather_forecasts (field_id, forecast_date DESC);
        """
    )

    # 3. irrigation_recommendations table
    op.create_table(
        "irrigation_recommendations",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("field_id", sa.String, nullable=False),
        sa.Column("timestamp", sa.DateTime(timezone=True), nullable=False),
        sa.Column("action", sa.String, nullable=False),
        sa.Column("recommended_depth_mm", sa.Float, nullable=False),
        sa.Column("recommended_volume_liters", sa.Float, nullable=False),
        sa.Column("pump_runtime_hours", sa.Float, nullable=False),
        sa.Column("explanation_root_depletion_dr", sa.Float, nullable=False),
        sa.Column("explanation_today_etc", sa.Float, nullable=False),
        sa.Column("explanation_forecast_rain_credit", sa.Float, nullable=False),
        sa.Column("explanation_net_water_need", sa.Float, nullable=False),
        sa.Column("explanation_summary", sa.String, nullable=True),
        sa.Column("is_fallback", sa.Boolean, nullable=False, server_default=sa.false()),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
    )
    op.create_index("ix_irrigation_recommendations_field_id", "irrigation_recommendations", ["field_id"])
    op.execute(
        """
        CREATE INDEX ix_rec_field_timestamp_desc
        ON irrigation_recommendations (field_id, timestamp DESC);
        """
    )


def downgrade() -> None:
    op.drop_index("ix_rec_field_timestamp_desc", table_name="irrigation_recommendations")
    op.drop_index("ix_irrigation_recommendations_field_id", table_name="irrigation_recommendations")
    op.drop_table("irrigation_recommendations")

    op.drop_index("ix_weather_field_date_desc", table_name="weather_forecasts")
    op.drop_index("ix_weather_forecasts_field_id", table_name="weather_forecasts")
    op.drop_table("weather_forecasts")

    op.drop_index("ix_fields_is_active", table_name="fields")
    op.drop_index("ix_fields_field_id", table_name="fields")
    op.drop_table("fields")
