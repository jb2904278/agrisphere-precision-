"""users, farms, agronomist client assignments, field inspection notes, read receipts

Revision ID: 0008
Revises: 0007
Create Date: 2026-11-03

ADDED (Story 14, Sub-Issue 14.1 - Agronomist Assignments & Field Inspection Notes Schema):
  - users: email (unique), full_name, role CHECK IN (farmer, agronomist,
    admin), organization_name, api_token_hash (unique, SHA-256), is_active.
  - farms: a client farm owned by a farmer (owner_user_id -> users.id).
  - fields.farm_id: nullable FK -> farms.id (existing fields stay NULL).
  - agronomist_client_assignments: agronomist_user_id + farmer_user_id
    (both -> users.id), UNIQUE pair, CHECK not self-assigned, CHECK
    revoked_at >= assigned_at, and a partial index on active (revoked_at IS
    NULL) assignments per agronomist.
  - field_inspection_notes: field_id (-> fields.field_id), agronomist,
    inspected_at, observations (non-blank), pest/disease severity 0-5,
    pest/disease names, recommended_actions, growth_stage_observed.
    Index on (field_id, inspected_at DESC).
  - inspection_note_read_receipts: note_id (-> notes, ON DELETE CASCADE),
    reader_user_id, read_at; UNIQUE (note_id, reader_user_id).
"""
from alembic import op
import sqlalchemy as sa

revision = "0008"
down_revision = "0007"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # 1. users
    op.create_table(
        "users",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("email", sa.String, nullable=False),
        sa.Column("full_name", sa.String, nullable=False),
        sa.Column("role", sa.String, nullable=False),
        sa.Column("organization_name", sa.String, nullable=True),
        sa.Column("api_token_hash", sa.String, nullable=True),
        sa.Column("is_active", sa.Boolean, nullable=False, server_default=sa.text("true")),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.CheckConstraint("role IN ('farmer', 'agronomist', 'admin')", name="ck_users_role"),
        sa.UniqueConstraint("api_token_hash", name="uq_users_api_token_hash"),
    )
    op.create_index("ix_users_id", "users", ["id"])
    op.create_index("ix_users_email", "users", ["email"], unique=True)

    # 2. farms
    op.create_table(
        "farms",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("name", sa.String, nullable=False),
        sa.Column("owner_user_id", sa.Integer, sa.ForeignKey("users.id"), nullable=False),
        sa.Column("location", sa.String, nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
    )
    op.create_index("ix_farms_id", "farms", ["id"])
    op.create_index("ix_farms_owner_user_id", "farms", ["owner_user_id"])

    # 3. fields.farm_id
    op.add_column("fields", sa.Column("farm_id", sa.Integer, nullable=True))
    op.create_foreign_key("fk_fields_farm_id_farms", "fields", "farms", ["farm_id"], ["id"])
    op.create_index("ix_fields_farm_id", "fields", ["farm_id"])

    # 4. agronomist_client_assignments
    op.create_table(
        "agronomist_client_assignments",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("agronomist_user_id", sa.Integer, sa.ForeignKey("users.id"), nullable=False),
        sa.Column("farmer_user_id", sa.Integer, sa.ForeignKey("users.id"), nullable=False),
        sa.Column("assigned_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.UniqueConstraint(
            "agronomist_user_id", "farmer_user_id",
            name="uq_assignments_agronomist_farmer",
        ),
        sa.CheckConstraint("agronomist_user_id <> farmer_user_id", name="ck_assignments_not_self"),
        sa.CheckConstraint(
            "revoked_at IS NULL OR revoked_at >= assigned_at",
            name="ck_assignments_revoked_after_assigned",
        ),
    )
    op.create_index("ix_agronomist_client_assignments_id", "agronomist_client_assignments", ["id"])
    op.create_index(
        "ix_agronomist_client_assignments_farmer_user_id",
        "agronomist_client_assignments",
        ["farmer_user_id"],
    )
    op.create_index(
        "ix_assignments_active_by_agronomist",
        "agronomist_client_assignments",
        ["agronomist_user_id"],
        postgresql_where=sa.text("revoked_at IS NULL"),
    )

    # 5. field_inspection_notes
    op.create_table(
        "field_inspection_notes",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("field_id", sa.String, sa.ForeignKey("fields.field_id"), nullable=False),
        sa.Column("agronomist_user_id", sa.Integer, sa.ForeignKey("users.id"), nullable=False),
        sa.Column("inspected_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("observations", sa.Text, nullable=False),
        sa.Column("pest_severity", sa.Integer, nullable=False, server_default=sa.text("0")),
        sa.Column("disease_severity", sa.Integer, nullable=False, server_default=sa.text("0")),
        sa.Column("pest_name", sa.String, nullable=True),
        sa.Column("disease_name", sa.String, nullable=True),
        sa.Column("recommended_actions", sa.Text, nullable=True),
        sa.Column("growth_stage_observed", sa.String, nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.CheckConstraint("pest_severity BETWEEN 0 AND 5", name="ck_inspection_notes_pest_severity"),
        sa.CheckConstraint("disease_severity BETWEEN 0 AND 5", name="ck_inspection_notes_disease_severity"),
        sa.CheckConstraint(
            "length(trim(observations)) > 0",
            name="ck_inspection_notes_observations_not_blank",
        ),
    )
    op.create_index("ix_field_inspection_notes_id", "field_inspection_notes", ["id"])
    op.create_index(
        "ix_field_inspection_notes_agronomist_user_id",
        "field_inspection_notes",
        ["agronomist_user_id"],
    )
    op.execute(
        """
        CREATE INDEX ix_inspection_notes_field_inspected_desc
        ON field_inspection_notes (field_id, inspected_at DESC)
        """
    )

    # 6. inspection_note_read_receipts
    op.create_table(
        "inspection_note_read_receipts",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column(
            "note_id", sa.Integer,
            sa.ForeignKey("field_inspection_notes.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("reader_user_id", sa.Integer, sa.ForeignKey("users.id"), nullable=False),
        sa.Column("read_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("note_id", "reader_user_id", name="uq_read_receipts_note_reader"),
    )
    op.create_index("ix_inspection_note_read_receipts_id", "inspection_note_read_receipts", ["id"])
    op.create_index(
        "ix_inspection_note_read_receipts_reader_user_id",
        "inspection_note_read_receipts",
        ["reader_user_id"],
    )


def downgrade() -> None:
    op.drop_table("inspection_note_read_receipts")
    op.drop_index("ix_inspection_notes_field_inspected_desc", table_name="field_inspection_notes")
    op.drop_table("field_inspection_notes")
    op.drop_table("agronomist_client_assignments")
    op.drop_index("ix_fields_farm_id", table_name="fields")
    op.drop_constraint("fk_fields_farm_id_farms", "fields", type_="foreignkey")
    op.drop_column("fields", "farm_id")
    op.drop_table("farms")
    op.drop_table("users")
