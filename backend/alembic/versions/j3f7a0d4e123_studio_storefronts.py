"""Studio storefront drafts, published catalogs and project-linked bookings."""

import sqlalchemy as sa

from alembic import op

revision = "j3f7a0d4e123"
down_revision = "h2e6f9c3d012"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "studio_storefronts",
        sa.Column("company_id", sa.Integer(), sa.ForeignKey("companies.id"), primary_key=True),
        sa.Column("revision", sa.Integer(), nullable=False),
        sa.Column("draft", sa.JSON(), nullable=False),
        sa.Column("published", sa.JSON(), nullable=True),
        sa.Column("created_at", sa.DateTime(), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), server_default=sa.func.now(), nullable=False),
    )
    op.create_table(
        "studio_storefront_assets",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column("company_id", sa.Integer(), sa.ForeignKey("companies.id"), nullable=False),
        sa.Column("storage_key", sa.String(512), nullable=False),
        sa.Column("size_bytes", sa.Integer(), nullable=False),
    )
    op.create_index(
        "ix_studio_storefront_assets_company_id", "studio_storefront_assets", ["company_id"]
    )
    op.add_column("bookings", sa.Column("shoot_project_id", sa.String(32), nullable=True))
    op.add_column("bookings", sa.Column("shoot_project_category", sa.String(50), nullable=True))


def downgrade():
    op.drop_column("bookings", "shoot_project_category")
    op.drop_column("bookings", "shoot_project_id")
    op.drop_table("studio_storefront_assets")
    op.drop_table("studio_storefronts")
