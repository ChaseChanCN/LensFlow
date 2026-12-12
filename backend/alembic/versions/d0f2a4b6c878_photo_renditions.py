"""Private, recoverable photo rendition versions (not formal deliveries).

Revision ID: d0f2a4b6c878
Revises: c9d1e3f5a767
"""

import sqlalchemy as sa

from alembic import op

revision = "d0f2a4b6c878"
down_revision = "c9d1e3f5a767"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "photo_renditions",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("order_id", sa.Integer(), sa.ForeignKey("orders.id"), nullable=False),
        sa.Column("photo_id", sa.Integer(), sa.ForeignKey("photos.id"), nullable=False),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("request_id", sa.String(36), nullable=False),
        sa.Column("draft_revision", sa.Integer(), nullable=False),
        sa.Column("version_no", sa.Integer(), nullable=False),
        sa.Column("parameters_json", sa.JSON(), nullable=False),
        sa.Column("source_sha256", sa.String(64), nullable=False),
        sa.Column("state", sa.String(16), nullable=False),
        sa.Column("lease_token", sa.String(32), nullable=False),
        sa.Column("lease_expires_at", sa.DateTime(), nullable=False),
        sa.Column("storage_key", sa.String(100)),
        sa.Column("sha256", sa.String(64)),
        sa.Column("size_bytes", sa.Integer()),
        sa.Column("width", sa.Integer()),
        sa.Column("height", sa.Integer()),
        sa.Column("mime", sa.String(32), nullable=False),
        sa.Column("failure_code", sa.String(48)),
        sa.Column("created_at", sa.DateTime(), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint("user_id", "request_id", name="uq_rendition_request"),
        sa.UniqueConstraint(
            "photo_id", "user_id", "draft_revision", "source_sha256", name="uq_rendition_draft"
        ),
        sa.UniqueConstraint("photo_id", "version_no", name="uq_rendition_version"),
        sa.CheckConstraint("version_no > 0 AND draft_revision > 0", name="ck_rendition_versions"),
        sa.CheckConstraint(
            "state IN ('queued','generating','storing','ready','failed')", name="ck_rendition_state"
        ),
    )
    op.create_index("ix_photo_renditions_order_id", "photo_renditions", ["order_id"])
    op.create_index("ix_photo_renditions_photo_id", "photo_renditions", ["photo_id"])


def downgrade():
    if op.get_bind().scalar(sa.text("SELECT count(*) FROM photo_renditions")):
        raise RuntimeError("Rendition history exists; archive assets and records before downgrade")
    op.drop_index("ix_photo_renditions_photo_id", table_name="photo_renditions")
    op.drop_index("ix_photo_renditions_order_id", table_name="photo_renditions")
    op.drop_table("photo_renditions")
