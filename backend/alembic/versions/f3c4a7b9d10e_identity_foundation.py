"""Independent photographer capability, verified email, phone provenance and audit."""

import sqlalchemy as sa

from alembic import op

revision = "f3c4a7b9d10e"
down_revision = "f2b4c6d8e090"
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table("sms_challenges") as batch:
        batch.add_column(
            sa.Column("verification_method", sa.String(24), nullable=False, server_default="sms")
        )
    with op.batch_alter_table("company_memberships") as batch:
        batch.add_column(
            sa.Column("is_photographer", sa.Boolean(), nullable=False, server_default=sa.false())
        )
    op.execute("UPDATE company_memberships SET is_photographer = TRUE WHERE role = 'photographer'")
    op.execute("UPDATE company_memberships SET is_bookable = FALSE WHERE role <> 'photographer'")
    with op.batch_alter_table("company_memberships") as batch:
        batch.create_check_constraint(
            "ck_membership_bookable_photographer", "NOT is_bookable OR is_photographer"
        )
        batch.create_check_constraint(
            "ck_membership_photographer_role",
            "NOT is_photographer OR role IN ('photographer','company_admin')",
        )
    with op.batch_alter_table("phone_identities") as batch:
        batch.add_column(
            sa.Column(
                "verification_method",
                sa.String(24),
                nullable=False,
                server_default="trusted_migration",
            )
        )
        batch.create_check_constraint(
            "ck_phone_verification_method",
            "verification_method IN ('sms','wechat_phone',"
            "'controlled_fixture','trusted_migration')",
        )
    op.create_table(
        "email_identities",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column("email", sa.String(255), nullable=False, unique=True),
        sa.Column(
            "user_id",
            sa.Integer(),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
            unique=True,
        ),
        sa.Column("verified_at", sa.DateTime(), nullable=False),
    )
    op.create_table(
        "email_verification_challenges",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column(
            "user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False
        ),
        sa.Column("email", sa.String(255), nullable=False),
        sa.Column("expected_identity_id", sa.String(32)),
        sa.Column("code_digest", sa.String(64), nullable=False),
        sa.Column("state", sa.String(8), nullable=False),
        sa.Column("attempts", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("expires_at", sa.DateTime(), nullable=False),
        sa.Column("consumed_at", sa.DateTime()),
        sa.CheckConstraint(
            "state IN ('sending','sent','failed','unknown')", name="ck_email_challenge_state"
        ),
        sa.CheckConstraint("attempts BETWEEN 0 AND 5", name="ck_email_challenge_attempts"),
    )
    op.create_index(
        "ix_email_verification_challenges_user_id", "email_verification_challenges", ["user_id"]
    )
    op.create_index(
        "ix_email_verification_challenges_expires_at",
        "email_verification_challenges",
        ["expires_at"],
    )
    op.create_table(
        "email_rate_buckets",
        sa.Column("key", sa.String(64), primary_key=True),
        sa.Column("count", sa.Integer(), nullable=False),
        sa.Column("expires_at", sa.DateTime(), nullable=False),
        sa.CheckConstraint("count >= 0", name="ck_email_rate_count"),
    )
    op.create_index("ix_email_rate_buckets_expires_at", "email_rate_buckets", ["expires_at"])


def downgrade():
    # Never discard active login bindings or erase fixture provenance during rollback.
    if not op.get_context().as_sql:
        connection = op.get_bind()
        if (
            connection.scalar(sa.text("SELECT COUNT(*) FROM email_identities"))
            or connection.scalar(
                sa.text(
                    "SELECT COUNT(*) FROM phone_identities "
                    "WHERE verification_method = 'controlled_fixture'"
                )
            )
            or connection.scalar(
                sa.text(
                    "SELECT COUNT(*) FROM sms_challenges "
                    "WHERE verification_method = 'controlled_fixture'"
                )
            )
        ):
            raise RuntimeError("Identity downgrade requires an operator-reviewed data restore")
    op.drop_table("email_rate_buckets")
    with op.batch_alter_table("sms_challenges") as batch:
        batch.drop_column("verification_method")
    op.drop_table("email_verification_challenges")
    op.drop_table("email_identities")
    with op.batch_alter_table("phone_identities") as batch:
        batch.drop_constraint("ck_phone_verification_method", type_="check")
        batch.drop_column("verification_method")
    with op.batch_alter_table("company_memberships") as batch:
        batch.drop_constraint("ck_membership_photographer_role", type_="check")
        batch.drop_constraint("ck_membership_bookable_photographer", type_="check")
        batch.drop_column("is_photographer")
