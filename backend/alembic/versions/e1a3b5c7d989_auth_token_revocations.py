"""Persistent current-session logout; existing users and identities unchanged."""

import sqlalchemy as sa

from alembic import op

revision = "e1a3b5c7d989"
down_revision = "d0f2a4b6c878"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "revoked_access_tokens",
        sa.Column("token_digest", sa.String(64), primary_key=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("expires_at", sa.DateTime(), nullable=False),
        sa.Column("revoked_at", sa.DateTime(), nullable=False),
    )
    op.create_index("ix_revoked_access_tokens_expires_at", "revoked_access_tokens", ["expires_at"])


def downgrade():
    # Deleting live revocations would silently restore logged-out credentials.
    if (
        op.get_bind()
        .execute(
            sa.text(
                "SELECT 1 FROM revoked_access_tokens WHERE expires_at > CURRENT_TIMESTAMP LIMIT 1"
            )
        )
        .first()
    ):
        raise RuntimeError("Unexpired token revocations exist; refusing unsafe downgrade")
    op.drop_table("revoked_access_tokens")
