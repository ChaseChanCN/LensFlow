"""Track storefront publications and preserve the shooting plan agreed at booking."""

import sqlalchemy as sa

from alembic import op

revision = "k4a8b1c2d234"
down_revision = "j3f7a0d4e123"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "studio_storefront_activity",
        sa.Column("company_id", sa.Integer(), sa.ForeignKey("companies.id"), primary_key=True),
        sa.Column("revision", sa.Integer(), primary_key=True),
        sa.Column("actor_id", sa.Integer(), nullable=False),
        sa.Column("action", sa.String(24), nullable=False),
        sa.Column("label", sa.String(100), nullable=False),
        sa.Column("created_at", sa.DateTime(), server_default=sa.func.now(), nullable=False),
    )
    op.add_column("bookings", sa.Column("shoot_project_snapshot", sa.JSON(), nullable=True))


def downgrade():
    op.drop_column("bookings", "shoot_project_snapshot")
    op.drop_table("studio_storefront_activity")
