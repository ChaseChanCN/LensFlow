"""One-use WeChat codes/proofs and explicit bindings to existing client users."""

import sqlalchemy as sa

from alembic import op

revision = "c9d1e3f5a767"
down_revision = "a8c0e2f4b656"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "wechat_identities",
        sa.Column("appid", sa.String(32), primary_key=True),
        sa.Column("openid_digest", sa.String(64), primary_key=True),
        sa.Column(
            "user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False
        ),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("consented_at", sa.DateTime(), nullable=False),
        sa.Column("consent_version", sa.String(40), nullable=False),
        sa.UniqueConstraint("appid", "user_id", name="uq_wechat_app_user"),
    )
    op.create_table(
        "wechat_phone_proofs",
        sa.Column("token_digest", sa.String(64), primary_key=True),
        sa.Column("appid", sa.String(32), nullable=False),
        sa.Column("openid_digest", sa.String(64), nullable=False),
        sa.Column("phone", sa.String(16), nullable=False),
        sa.Column("purpose", sa.String(8), nullable=False),
        sa.Column("attempts", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("expires_at", sa.DateTime(), nullable=False),
        sa.Column("consumed_at", sa.DateTime()),
        sa.CheckConstraint("purpose IN ('enroll','link')", name="ck_wechat_proof_purpose"),
        sa.CheckConstraint("attempts BETWEEN 0 AND 5", name="ck_wechat_proof_attempts"),
    )
    op.create_index("ix_wechat_phone_proofs_expires_at", "wechat_phone_proofs", ["expires_at"])
    op.create_table(
        "wechat_code_uses",
        sa.Column("code_digest", sa.String(64), primary_key=True),
        sa.Column("kind", sa.String(8), nullable=False),
        sa.Column("state", sa.String(12), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("expires_at", sa.DateTime(), nullable=False),
        sa.CheckConstraint("kind IN ('phone','login')", name="ck_wechat_code_kind"),
        sa.CheckConstraint(
            "state IN ('pending','succeeded','rejected','unknown')", name="ck_wechat_code_state"
        ),
    )
    op.create_index("ix_wechat_code_uses_expires_at", "wechat_code_uses", ["expires_at"])
    op.create_table(
        "wechat_rate_buckets",
        sa.Column("key", sa.String(64), primary_key=True),
        sa.Column("count", sa.Integer(), nullable=False),
        sa.Column("expires_at", sa.DateTime(), nullable=False),
        sa.CheckConstraint("count >= 0", name="ck_wechat_rate_count"),
    )
    op.create_index("ix_wechat_rate_buckets_expires_at", "wechat_rate_buckets", ["expires_at"])


def downgrade():
    if op.get_bind().execute(sa.text("SELECT 1 FROM wechat_identities LIMIT 1")).first():
        raise RuntimeError(
            "WeChat bindings exist; refusing lossy downgrade without approved recovery"
        )
    for name in (
        "wechat_rate_buckets",
        "wechat_code_uses",
        "wechat_phone_proofs",
        "wechat_identities",
    ):
        op.drop_table(name)
