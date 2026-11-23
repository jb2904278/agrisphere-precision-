"""users -> UUID keys, roles, user_roles, bcrypt password_hash, audit_logs

Revision ID: 0009
Revises: 0008
Create Date: 2026-11-19

ADDED (Story 5, Sub-Issue 5.1 - Users, Roles, Permissions & Audit Schema):
  - roles: id UUID, name UNIQUE, description. Seeded with farmer,
    agronomist, buyer and admin.
  - users.id: integer -> UUID (gen_random_uuid()). Existing rows keep their
    links: every column pointing at a user (farms.owner_user_id,
    agronomist_client_assignments.agronomist_user_id / farmer_user_id,
    field_inspection_notes.agronomist_user_id,
    inspection_note_read_receipts.reader_user_id) is converted to the same
    new UUID, and its foreign key, indexes and constraints are re-created.
  - user_roles: (user_id -> users ON DELETE CASCADE, role_id -> roles
    ON DELETE RESTRICT) PRIMARY KEY, assigned_at, assigned_by (-> users,
    ON DELETE SET NULL). Filled from the old users.role column, which is
    then dropped together with ck_users_role.
  - users.password_hash VARCHAR(60) with CHECK: NULL or a 60-char hash
    starting "$2b$12$" (bcrypt, salt factor 12). Also updated_at and
    last_login_at.
  - audit_logs: id UUID, actor_user_id (-> users ON DELETE RESTRICT),
    action, entity_type, entity_id, details JSONB, ip_address, created_at.
    Indexes on (entity_type, entity_id) and (actor_user_id, created_at DESC).
    Trigger audit_logs_block_changes() rejects UPDATE, DELETE and TRUNCATE,
    so the log is append-only.

  downgrade() reverses all of it. User ids go back to integers numbered
  1..n by created_at (the original numbers are not kept). It refuses to run
  while any user has no farmer/agronomist/admin role (e.g. buyer-only
  users), because the old users.role column can't hold them.

  PostgreSQL only (gen_random_uuid() needs PostgreSQL 13+).
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "0009"
down_revision = "0008"
branch_labels = None
depends_on = None

ROLES = {
    "farmer": "Manages their own farms and fields",
    "agronomist": "Consultant with access to assigned client farms",
    "buyer": "Sees anonymized regional market data only",
    "admin": "System management",
}
OLD_ROLES = ("farmer", "agronomist", "admin")

# (table, column) pairs that point at users.id
USER_FK_COLUMNS = [
    ("farms", "owner_user_id"),
    ("agronomist_client_assignments", "agronomist_user_id"),
    ("agronomist_client_assignments", "farmer_user_id"),
    ("field_inspection_notes", "agronomist_user_id"),
    ("inspection_note_read_receipts", "reader_user_id"),
]


def _swap_user_ids(new_type: str, fill_new_id_sql: list) -> None:
    """
    Change users.id (and every column pointing at it) to new_type.
    fill_new_id_sql adds and fills users.new_id. Each child column gets the
    new id of the user it pointed at, then the old columns are dropped
    (Postgres drops their FKs, indexes and constraints with them) and the
    new columns take their place.
    """
    for stmt in fill_new_id_sql:
        op.execute(stmt)
    for table, col in USER_FK_COLUMNS:
        op.execute(f"ALTER TABLE {table} ADD COLUMN {col}_new {new_type}")
        op.execute(f"UPDATE {table} SET {col}_new = u.new_id FROM users u WHERE u.id = {table}.{col}")
    for table, col in USER_FK_COLUMNS:
        op.execute(f"ALTER TABLE {table} DROP COLUMN {col}")

    op.execute("ALTER TABLE users DROP COLUMN id")  # also drops users_pkey and ix_users_id
    op.execute("ALTER TABLE users RENAME COLUMN new_id TO id")
    op.execute("ALTER TABLE users ADD CONSTRAINT users_pkey PRIMARY KEY (id)")

    for table, col in USER_FK_COLUMNS:
        op.execute(f"ALTER TABLE {table} RENAME COLUMN {col}_new TO {col}")
        op.execute(f"ALTER TABLE {table} ALTER COLUMN {col} SET NOT NULL")
        op.create_foreign_key(f"{table}_{col}_fkey", table, "users", [col], ["id"])

    # Re-create what 0008 had on those columns
    op.create_index("ix_farms_owner_user_id", "farms", ["owner_user_id"])
    op.create_unique_constraint(
        "uq_assignments_agronomist_farmer", "agronomist_client_assignments",
        ["agronomist_user_id", "farmer_user_id"],
    )
    op.create_check_constraint(
        "ck_assignments_not_self", "agronomist_client_assignments",
        "agronomist_user_id <> farmer_user_id",
    )
    op.create_index(
        "ix_agronomist_client_assignments_farmer_user_id",
        "agronomist_client_assignments", ["farmer_user_id"],
    )
    op.create_index(
        "ix_assignments_active_by_agronomist", "agronomist_client_assignments",
        ["agronomist_user_id"], postgresql_where=sa.text("revoked_at IS NULL"),
    )
    op.create_index(
        "ix_field_inspection_notes_agronomist_user_id",
        "field_inspection_notes", ["agronomist_user_id"],
    )
    op.create_index(
        "ix_inspection_note_read_receipts_reader_user_id",
        "inspection_note_read_receipts", ["reader_user_id"],
    )
    op.create_unique_constraint(
        "uq_read_receipts_note_reader", "inspection_note_read_receipts",
        ["note_id", "reader_user_id"],
    )


def upgrade() -> None:
    # 1. roles (+ the four seeded rows)
    roles = op.create_table(
        "roles",
        sa.Column("id", sa.Uuid, primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("name", sa.String(32), nullable=False),
        sa.Column("description", sa.String, nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.UniqueConstraint("name", name="roles_name_key"),
    )
    op.bulk_insert(roles, [{"name": n, "description": d} for n, d in ROLES.items()])

    # 2. users.id integer -> UUID, keeping every existing link
    _swap_user_ids("uuid", [
        "ALTER TABLE users ADD COLUMN new_id uuid NOT NULL DEFAULT gen_random_uuid()",
    ])

    # 3. user_roles, filled from the old users.role column
    op.create_table(
        "user_roles",
        sa.Column("user_id", sa.Uuid, sa.ForeignKey("users.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("role_id", sa.Uuid, sa.ForeignKey("roles.id", ondelete="RESTRICT"), primary_key=True),
        sa.Column("assigned_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("assigned_by", sa.Uuid, sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
    )
    op.create_index("ix_user_roles_role_id", "user_roles", ["role_id"])
    op.execute(
        "INSERT INTO user_roles (user_id, role_id) "
        "SELECT u.id, r.id FROM users u JOIN roles r ON r.name = u.role"
    )
    op.drop_constraint("ck_users_role", "users", type_="check")
    op.drop_column("users", "role")

    # 4. bcrypt password storage + bookkeeping columns
    op.add_column("users", sa.Column("password_hash", sa.String(60), nullable=True))
    op.add_column("users", sa.Column("last_login_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("users", sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now()))
    op.create_check_constraint(
        "ck_users_password_hash_bcrypt12", "users",
        "password_hash IS NULL OR (length(password_hash) = 60 AND password_hash LIKE '$2b$12$%')",
    )

    # 5. audit_logs (append-only)
    op.create_table(
        "audit_logs",
        sa.Column("id", sa.Uuid, primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("actor_user_id", sa.Uuid, sa.ForeignKey("users.id", ondelete="RESTRICT"), nullable=True),
        sa.Column("action", sa.String(64), nullable=False),
        sa.Column("entity_type", sa.String(64), nullable=False),
        sa.Column("entity_id", sa.String, nullable=False),
        sa.Column("details", postgresql.JSONB, nullable=True),
        sa.Column("ip_address", sa.String(45), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint("length(trim(action)) > 0", name="ck_audit_logs_action_not_blank"),
    )
    op.create_index("ix_audit_logs_entity", "audit_logs", ["entity_type", "entity_id"])
    op.execute("CREATE INDEX ix_audit_logs_actor_created_desc ON audit_logs (actor_user_id, created_at DESC)")
    op.execute(
        """
        CREATE OR REPLACE FUNCTION audit_logs_block_changes() RETURNS trigger AS $$
        BEGIN
            RAISE EXCEPTION USING MESSAGE = 'audit_logs is append-only (' || TG_OP || ' blocked)';
        END;
        $$ LANGUAGE plpgsql
        """
    )
    op.execute(
        "CREATE TRIGGER trg_audit_logs_immutable BEFORE UPDATE OR DELETE ON audit_logs "
        "FOR EACH ROW EXECUTE FUNCTION audit_logs_block_changes()"
    )
    op.execute(
        "CREATE TRIGGER trg_audit_logs_no_truncate BEFORE TRUNCATE ON audit_logs "
        "FOR EACH STATEMENT EXECUTE FUNCTION audit_logs_block_changes()"
    )


def downgrade() -> None:
    # Refuse before changing anything if some user has no role the old schema allows
    old = ", ".join(f"'{r}'" for r in OLD_ROLES)
    stranded = op.get_bind().execute(sa.text(
        "SELECT count(*) FROM users u WHERE NOT EXISTS ("
        " SELECT 1 FROM user_roles ur JOIN roles r ON r.id = ur.role_id"
        f" WHERE ur.user_id = u.id AND r.name IN ({old}))"
    )).scalar()
    if stranded:
        raise RuntimeError(
            f"{stranded} user(s) have no farmer/agronomist/admin role (e.g. buyers). "
            "Give them one of those roles or remove them before downgrading."
        )

    # 5. audit_logs
    op.execute("DROP TABLE audit_logs")  # drops its triggers too
    op.execute("DROP FUNCTION IF EXISTS audit_logs_block_changes()")

    # 4. password / bookkeeping columns
    op.drop_constraint("ck_users_password_hash_bcrypt12", "users", type_="check")
    op.drop_column("users", "updated_at")
    op.drop_column("users", "last_login_at")
    op.drop_column("users", "password_hash")

    # 3. back to a single users.role (highest of admin > agronomist > farmer)
    op.add_column("users", sa.Column("role", sa.String, nullable=True))
    op.execute(
        "UPDATE users u SET role = ("
        " SELECT r.name FROM user_roles ur JOIN roles r ON r.id = ur.role_id"
        f" WHERE ur.user_id = u.id AND r.name IN ({old})"
        " ORDER BY CASE r.name WHEN 'admin' THEN 1 WHEN 'agronomist' THEN 2 ELSE 3 END"
        " LIMIT 1)"
    )
    op.alter_column("users", "role", nullable=False)
    op.create_check_constraint("ck_users_role", "users", f"role IN ({old})")
    op.drop_table("user_roles")
    op.drop_table("roles")

    # 2. users.id UUID -> integer (renumbered 1..n)
    _swap_user_ids("integer", [
        "ALTER TABLE users ADD COLUMN new_id integer",
        "UPDATE users SET new_id = s.rn FROM ("
        " SELECT id, ROW_NUMBER() OVER (ORDER BY created_at, email) AS rn FROM users"
        ") s WHERE s.id = users.id",
        "ALTER TABLE users ALTER COLUMN new_id SET NOT NULL",
    ])
    op.execute("CREATE SEQUENCE users_id_seq OWNED BY users.id")
    op.execute("ALTER TABLE users ALTER COLUMN id SET DEFAULT nextval('users_id_seq')")
    op.execute("SELECT setval('users_id_seq', COALESCE((SELECT MAX(id) FROM users), 0) + 1, false)")
    op.create_index("ix_users_id", "users", ["id"])
