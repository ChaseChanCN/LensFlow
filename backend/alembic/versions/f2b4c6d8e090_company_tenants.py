"""Add reviewed company tenancy without assigning or rewriting historical rows."""

import sqlalchemy as sa

from alembic import op

revision = "f2b4c6d8e090"
down_revision = "e1a3b5c7d989"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "companies",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("name", sa.String(100), nullable=False),
        sa.Column("normalized_name", sa.String(200), nullable=False, unique=True),
        sa.Column("description", sa.Text()),
        sa.Column("contact_phone", sa.String(20)),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column("founder_user_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("reviewed_by", sa.Integer(), sa.ForeignKey("users.id")),
        sa.Column("reviewed_at", sa.DateTime()),
        sa.Column("review_reason", sa.String(1000)),
        sa.Column("created_at", sa.DateTime(), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint(
            "status IN ('pending','approved','rejected','suspended')", name="ck_company_status"
        ),
    )
    for field in ("status", "founder_user_id"):
        op.create_index(f"ix_companies_{field}", "companies", [field])
    op.create_table(
        "company_memberships",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("company_id", sa.Integer(), sa.ForeignKey("companies.id"), nullable=False),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("role", sa.String(20), nullable=False),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column("is_bookable", sa.Boolean(), nullable=False),
        sa.Column("approved_at", sa.DateTime()),
        sa.Column("created_at", sa.DateTime(), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint("company_id", "user_id", name="uq_company_membership_user"),
        sa.CheckConstraint(
            "role IN ('company_admin','photographer','staff')", name="ck_membership_role"
        ),
        sa.CheckConstraint(
            "status IN ('pending','active','rejected','disabled')", name="ck_membership_status"
        ),
        sa.CheckConstraint(
            "NOT is_bookable OR role IN ('photographer','company_admin')",
            name="ck_membership_bookable",
        ),
    )
    for field in ("company_id", "user_id", "status"):
        op.create_index(f"ix_company_memberships_{field}", "company_memberships", [field])
    op.create_index(
        "uq_membership_live_user",
        "company_memberships",
        ["user_id"],
        unique=True,
        sqlite_where=sa.text("status IN ('pending','active')"),
        postgresql_where=sa.text("status IN ('pending','active')"),
    )
    op.create_table(
        "company_reviews",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("company_id", sa.Integer(), sa.ForeignKey("companies.id"), nullable=False),
        sa.Column("actor_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("from_status", sa.String(20), nullable=False),
        sa.Column("to_status", sa.String(20), nullable=False),
        sa.Column("reason", sa.String(1000)),
        sa.Column("created_at", sa.DateTime(), nullable=False),
    )
    op.create_index("ix_company_reviews_company_id", "company_reviews", ["company_id"])
    for table in ("bookings", "orders"):
        with op.batch_alter_table(table) as batch:
            batch.add_column(sa.Column("company_id", sa.Integer(), nullable=True))
            batch.create_foreign_key(f"fk_{table}_company_id", "companies", ["company_id"], ["id"])
            batch.create_index(f"ix_{table}_company_id", ["company_id"])


def downgrade():
    # Dropping a populated tenant boundary would expose or orphan live business.
    bind = op.get_bind()
    if bind.execute(sa.text("SELECT 1 FROM companies LIMIT 1")).first():
        raise RuntimeError(
            "Company data exists; restore a verified backup instead of destructive downgrade"
        )
    for table in ("bookings", "orders"):
        with op.batch_alter_table(table) as batch:
            batch.drop_index(f"ix_{table}_company_id")
            batch.drop_constraint(f"fk_{table}_company_id", type_="foreignkey")
            batch.drop_column("company_id")
    op.drop_table("company_reviews")
    op.drop_table("company_memberships")
    op.drop_table("companies")
