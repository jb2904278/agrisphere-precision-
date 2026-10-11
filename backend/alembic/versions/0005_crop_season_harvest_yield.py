"""crop_seasons: actual harvest date and final yield

Revision ID: 0005
Revises: 0004
Create Date: 2026-10-10

FIXES (Story 12 audit):
  - [Harvest with yield] Adds crop_seasons.actual_harvest_date (date) and
    final_yield_t_per_ha (tonnes per hectare), both NULL until harvest.
  - CHECKs: yield >= 0, actual_harvest_date > planting_date, and a
    'completed' season must have both values.

Note: the last CHECK fails if the table already holds 'completed' seasons
without harvest data (possible only if seasons were completed through the
old PATCH endpoint). Fill those rows in, or set them to 'cancelled', first.
"""
from alembic import op
import sqlalchemy as sa

revision = "0005"
down_revision = "0004"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("crop_seasons", sa.Column("actual_harvest_date", sa.Date, nullable=True))
    op.add_column("crop_seasons", sa.Column("final_yield_t_per_ha", sa.Float, nullable=True))
    op.create_check_constraint(
        "ck_crop_seasons_yield_non_negative",
        "crop_seasons",
        "final_yield_t_per_ha IS NULL OR final_yield_t_per_ha >= 0",
    )
    op.create_check_constraint(
        "ck_crop_seasons_actual_harvest_after_planting",
        "crop_seasons",
        "actual_harvest_date IS NULL OR actual_harvest_date > planting_date",
    )
    op.create_check_constraint(
        "ck_crop_seasons_completed_has_harvest",
        "crop_seasons",
        "status <> 'completed' OR "
        "(actual_harvest_date IS NOT NULL AND final_yield_t_per_ha IS NOT NULL)",
    )


def downgrade() -> None:
    op.drop_constraint("ck_crop_seasons_completed_has_harvest", "crop_seasons", type_="check")
    op.drop_constraint("ck_crop_seasons_actual_harvest_after_planting", "crop_seasons", type_="check")
    op.drop_constraint("ck_crop_seasons_yield_non_negative", "crop_seasons", type_="check")
    op.drop_column("crop_seasons", "final_yield_t_per_ha")
    op.drop_column("crop_seasons", "actual_harvest_date")
