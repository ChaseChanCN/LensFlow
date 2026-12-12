"""Add optional customer profile fields without rewriting existing users."""

import sqlalchemy as sa

from alembic import op

revision = "h2e6f9c3d012"
down_revision = "g1d5e8b2c901"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "customer_profiles",
        sa.Column(
            "user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
        ),
        sa.Column("nickname", sa.String(100), nullable=True),
        sa.Column("gender", sa.String(6), nullable=True),
        sa.Column("birthday", sa.String(5), nullable=True),
        sa.Column("avatar", sa.LargeBinary(), nullable=True),
        sa.CheckConstraint("gender IN ('female','male')", name="ck_customer_profile_gender"),
    )


def downgrade():
    op.drop_table("customer_profiles")
