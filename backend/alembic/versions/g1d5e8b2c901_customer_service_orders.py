"""Stable customer service identities and explicitly public studio logos.

Additive only: never update/delete existing Booking, Order, identity or media.
The cloud package binds this migration to its verified f3c4a7b9d10e parent.
"""

from uuid import uuid4

import sqlalchemy as sa

from alembic import op

revision = "g1d5e8b2c901"
down_revision = "f3c4a7b9d10e"
branch_labels = None
depends_on = None


def backfill(connection):
    meta = sa.MetaData()
    bookings = sa.Table("bookings", meta, autoload_with=connection)
    orders = sa.Table("orders", meta, autoload_with=connection)
    services = sa.Table("customer_service_orders", meta, autoload_with=connection)
    if connection.dialect.name == "postgresql":
        # Reconciliation after the API swap serializes with request-side inserts;
        # an in-flight booking cannot be assigned two service identities.
        connection.exec_driver_sql("LOCK TABLE customer_service_orders IN SHARE ROW EXCLUSIVE MODE")
    b_company = bookings.c.get("company_id")
    o_company = orders.c.get("company_id")
    last = 0
    while True:
        rows = (
            connection.execute(
                sa.select(bookings).where(bookings.c.id > last).order_by(bookings.c.id).limit(500)
            )
            .mappings()
            .all()
        )
        if not rows:
            break
        existing = set(
            connection.scalars(
                sa.select(services.c.booking_id).where(
                    services.c.booking_id.in_([r["id"] for r in rows])
                )
            )
        )
        values = [
            {
                "id": uuid4().hex,
                "booking_id": r["id"],
                "legacy_order_id": None,
                "client_id": r["client_id"],
                "company_id": r.get("company_id"),
                "created_at": r["created_at"],
            }
            for r in rows
            if r["id"] not in existing
        ]
        if values:
            connection.execute(services.insert(), values)
        last = rows[-1]["id"]
    match = sa.and_(
        bookings.c.id == orders.c.booking_id, bookings.c.client_id == orders.c.client_id
    )
    if b_company is not None and o_company is not None:
        match = sa.and_(match, b_company.is_not_distinct_from(o_company))
    last = 0
    while True:
        rows = (
            connection.execute(
                sa.select(orders)
                .where(orders.c.id > last, ~sa.exists().where(match))
                .order_by(orders.c.id)
                .limit(500)
            )
            .mappings()
            .all()
        )
        if not rows:
            break
        existing = set(
            connection.scalars(
                sa.select(services.c.legacy_order_id).where(
                    services.c.legacy_order_id.in_([r["id"] for r in rows])
                )
            )
        )
        values = [
            {
                "id": uuid4().hex,
                "booking_id": None,
                "legacy_order_id": r["id"],
                "client_id": r["client_id"],
                "company_id": r.get("company_id"),
                "created_at": r["created_at"],
            }
            for r in rows
            if r["id"] not in existing
        ]
        if values:
            connection.execute(services.insert(), values)
        last = rows[-1]["id"]


def upgrade():
    op.create_table(
        "customer_service_orders",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column(
            "booking_id",
            sa.Integer(),
            sa.ForeignKey("bookings.id", ondelete="CASCADE"),
            unique=True,
        ),
        sa.Column(
            "legacy_order_id",
            sa.Integer(),
            sa.ForeignKey("orders.id", ondelete="CASCADE"),
            unique=True,
        ),
        sa.Column("client_id", sa.Integer(), nullable=False),
        sa.Column("company_id", sa.Integer()),
        sa.Column("resolution", sa.String(20)),
        sa.Column("resolution_reason", sa.Text()),
        sa.Column("preferred_time", sa.String(5)),
        sa.Column("created_at", sa.DateTime(), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint(
            "(booking_id IS NOT NULL AND legacy_order_id IS NULL) OR "
            "(booking_id IS NULL AND legacy_order_id IS NOT NULL)",
            name="ck_customer_service_anchor",
        ),
        sa.CheckConstraint(
            "resolution IS NULL OR resolution = 'rejected'", name="ck_customer_service_resolution"
        ),
    )
    op.create_index(
        "ix_customer_service_orders_client_id", "customer_service_orders", ["client_id"]
    )
    op.create_index(
        "ix_customer_service_orders_company_id", "customer_service_orders", ["company_id"]
    )
    op.create_table(
        "studio_public_logos",
        sa.Column("company_id", sa.Integer(), primary_key=True),
        sa.Column("storage_key", sa.String(500), nullable=False),
        sa.Column("digest", sa.String(64), nullable=False),
        sa.Column("mime", sa.String(20), nullable=False),
        sa.Column("size_bytes", sa.Integer(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False, server_default=sa.func.now()),
    )
    backfill(op.get_bind())


def downgrade():
    # An image rollback must retain assigned public IDs and logo references.
    # Destructive removal requires an explicit external snapshot/recovery plan.
    if op.get_bind().scalar(sa.text("SELECT count(*) FROM customer_service_orders")):
        raise RuntimeError("Service identities exist; retain additive schema on image rollback")
    if op.get_bind().scalar(sa.text("SELECT count(*) FROM studio_public_logos")):
        raise RuntimeError("Public logos exist; explicit recovery required before downgrade")
    op.drop_table("studio_public_logos")
    op.drop_index("ix_customer_service_orders_company_id", table_name="customer_service_orders")
    op.drop_index("ix_customer_service_orders_client_id", table_name="customer_service_orders")
    op.drop_table("customer_service_orders")
