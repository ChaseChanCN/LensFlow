"""Rehearse the f3 backup, restore, and g1 migration on disposable synthetic data."""

import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
from datetime import datetime
from pathlib import Path
from time import monotonic
from uuid import uuid4

import pytest
from alembic.config import Config
from alembic.script import ScriptDirectory
from sqlalchemy import inspect, text
from sqlalchemy.exc import IntegrityError, OperationalError
from sqlalchemy.orm import Session

from app.models.auth_session import RevokedAccessToken
from app.models.booking import Booking
from app.models.company import Company, CompanyMembership
from app.models.delivery import Delivery
from app.models.email_identity import EmailIdentity
from app.models.order import Order
from app.models.photo import Photo
from app.models.retouch import RetouchTask, RetouchVersion
from app.models.selection import SelectionSet, SelectionSubmission
from app.models.sms_auth import PhoneIdentity
from app.models.user import User
from app.models.wechat_auth import WechatIdentity
from app.services.customer_service_orders import get_service
from app.services.schema_readiness import schema_ready
from scripts.postgres_sandbox import (
    OwnedPostgres,
    SafetyError,
    admin_configuration,
    identity_from_environment,
)

pytestmark = pytest.mark.postgres

BACKEND = Path(__file__).resolve().parents[2]
F3 = "f3c4a7b9d10e"
G1 = "g1d5e8b2c901"
COMPANION_TABLES = {"customer_service_orders", "studio_public_logos"}
FIXTURE_TIME = datetime(2026, 1, 12, 10)


def verify_owned(owned, connection):
    owned.identity.verify(connection)
    if connection.scalar(text("SELECT current_database()")) != owned.identity.name:
        raise SafetyError("Connection opened a different database from the owned target")


def run_cli(args, env):
    return subprocess.run(
        args,
        env=env,
        cwd=BACKEND,
        timeout=90,
        stdin=subprocess.DEVNULL,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )


def run_alembic(owned, action, revision, *, check=True):
    with owned.engine.connect() as connection:
        verify_owned(owned, connection)
    env = (
        os.environ
        | owned.identity.environment(owned.url)
        | {
            "APP_ENV": "development",
            "SMS_ENABLED": "false",
            "WECHAT_AUTH_ENABLED": "false",
            "NOTIFICATIONS_ENABLED": "false",
            "PYTHONDONTWRITEBYTECODE": "1",
        }
    )
    command = [sys.executable, "-m", "alembic", "-c", "alembic.ini", action, revision]
    result = run_cli(command, env)
    if check:
        assert result.returncode == 0, result.stderr
    return result


def native_tool(executable, owned, *args):
    with owned.engine.connect() as connection:
        verify_owned(owned, connection)
    url = owned.url
    # Prevent libpq service files or an inherited endpoint from changing the target.
    env = {key: value for key, value in os.environ.items() if not key.upper().startswith("PG")}
    env.update(PGCONNECT_TIMEOUT="5", PGPASSWORD=url.password or "")
    result = run_cli(
        [
            executable,
            "--host",
            url.host,
            "--port",
            str(url.port or 5432),
            "--username",
            url.username,
            "--dbname",
            url.database,
            "--no-password",
            *args,
        ],
        env,
    )
    assert result.returncode == 0, result.stderr


def snapshot(owned):
    with owned.engine.connect() as connection:
        verify_owned(owned, connection)
        quote = connection.dialect.identifier_preparer.quote_identifier
        tables = sorted(
            set(inspect(connection).get_table_names(schema="public")) - {"alembic_version"}
        )
        rows = {
            table: connection.scalars(
                text(
                    f"SELECT to_jsonb(t)::text FROM public.{quote(table)} AS t "
                    "ORDER BY to_jsonb(t)::text"
                )
            ).all()
            for table in tables
        }
        sequences = connection.execute(
            text(
                "SELECT sequencename, last_value FROM pg_sequences WHERE schemaname='public' "
                "ORDER BY sequencename"
            )
        ).all()
        extensions = connection.execute(
            text("SELECT extname, extversion FROM pg_extension ORDER BY extname")
        ).all()
        columns = connection.execute(
            text(
                "SELECT table_name, column_name, data_type, is_nullable, column_default, "
                "character_maximum_length FROM information_schema.columns "
                "WHERE table_schema = 'public' AND table_name <> 'alembic_version' "
                "ORDER BY table_name, ordinal_position"
            )
        ).all()
        return {
            "rows": rows,
            "columns": columns,
            "sequences": sequences,
            "extensions": extensions,
            "timezone": connection.scalar(text("SHOW TIME ZONE")),
            "server": connection.scalar(text("SHOW server_version")),
            "revision": connection.scalar(text("SELECT version_num FROM alembic_version")),
        }


def old_booking(client_id, photographer_id, company_id=None, status="confirmed"):
    return Booking(
        client_id=client_id,
        photographer_id=photographer_id,
        company_id=company_id,
        status=status,
        shoot_type="portrait",
        contact_info="synthetic migration fixture",
    )


def seed_history(owned):
    with Session(owned.engine) as db:
        verify_owned(owned, db.connection())
        photographer = User(name="Synthetic photographer", role="photographer")
        customer = User(name="Synthetic customer", role="client")
        other = User(name="Synthetic inactive customer", role="client", is_active=False)
        db.add_all([photographer, customer, other])
        db.flush()
        studio = Company(
            name="Synthetic studio",
            normalized_name="lf045 studio",
            founder_user_id=photographer.id,
            status="approved",
        )
        suspended = Company(
            name="Synthetic suspended studio",
            normalized_name="lf045 suspended",
            founder_user_id=photographer.id,
            status="suspended",
        )
        db.add_all([studio, suspended])
        db.flush()
        db.add_all(
            [
                CompanyMembership(
                    company_id=studio.id,
                    user_id=photographer.id,
                    role="company_admin",
                    status="active",
                    is_photographer=True,
                    is_bookable=False,
                ),
                PhoneIdentity(
                    phone="+8613800000091",
                    user_id=customer.id,
                    verified_at=FIXTURE_TIME,
                    verification_method="trusted_migration",
                ),
                EmailIdentity(
                    id="2" * 32,
                    email="customer@lf045.invalid",
                    user_id=customer.id,
                    verified_at=FIXTURE_TIME,
                ),
                WechatIdentity(
                    appid="wx0000000000000000",
                    openid_digest="3" * 64,
                    user_id=customer.id,
                    created_at=FIXTURE_TIME,
                    consented_at=FIXTURE_TIME,
                    consent_version="synthetic",
                ),
                RevokedAccessToken(
                    token_digest="4" * 64,
                    user_id=customer.id,
                    revoked_at=FIXTURE_TIME,
                    expires_at=datetime(2026, 1, 13, 10),
                ),
            ]
        )
        bookings = [
            old_booking(customer.id, photographer.id),
            old_booking(customer.id, photographer.id, studio.id),
            old_booking(customer.id, photographer.id, studio.id),
        ]
        db.add_all(bookings)
        db.flush()
        legacy, regular, ambiguous = bookings
        links = [
            (legacy.id, customer.id, None, "DELIVERED"),
            (regular.id, customer.id, studio.id, "WAITING_CLIENT_CONFIRM"),
            (ambiguous.id, customer.id, studio.id, "CONFIRMED"),
            (ambiguous.id, customer.id, studio.id, "WAITING_UPLOAD"),
            (regular.id, other.id, studio.id, "CONFIRMED"),
            (regular.id, customer.id, suspended.id, "CONFIRMED"),
            (2**31 - 1, customer.id, None, "WAITING_UPLOAD"),
        ]
        orders = [
            Order(
                booking_id=bid,
                client_id=uid,
                company_id=cid,
                photographer_id=photographer.id,
                status=status,
            )
            for bid, uid, cid, status in links
        ]
        db.add_all(orders)
        db.flush()
        photo = Photo(
            order_id=orders[1].id,
            filename="fixture.jpg",
            storage_key="synthetic/source.jpg",
            mime="image/jpeg",
            size_bytes=50,
        )
        selection = SelectionSet(order_id=orders[1].id, max_select=1, published_at=FIXTURE_TIME)
        db.add_all([photo, selection])
        db.flush()
        retouch = RetouchTask(order_id=orders[1].id, photo_id=photo.id, status="preview_uploaded")
        db.add(retouch)
        db.flush()
        db.add_all(
            [
                SelectionSubmission(
                    selection_set_id=selection.id, selected_photo_ids=str(photo.id)
                ),
                RetouchVersion(retouch_task_id=retouch.id, storage_key="synthetic/preview.jpg"),
                Delivery(
                    order_id=orders[0].id,
                    storage_key="synthetic/delivery.jpg",
                    filename="fixture-delivery.jpg",
                ),
            ]
        )
        expected = {(b.id, None): (b.client_id, b.company_id) for b in bookings}
        expected.update({(None, o.id): (o.client_id, o.company_id) for o in orders[4:]})
        identities = (customer.id, photographer.id, studio.id, ambiguous.id)
        db.commit()
        return expected, identities


def services(owned):
    with owned.engine.connect() as connection:
        verify_owned(owned, connection)
        rows = connection.execute(
            text(
                "SELECT id, booking_id, legacy_order_id, client_id, company_id "
                "FROM public.customer_service_orders"
            )
        )
        return {
            (row.booking_id, row.legacy_order_id): (row.id, row.client_id, row.company_id)
            for row in rows
        }


def check_anchor_constraints(owned, existing, late_booking, late_order, user_id):
    booking = next(bid for bid, _ in existing if bid is not None)
    order = next(oid for _, oid in existing if oid is not None)
    with owned.engine.begin() as connection:
        verify_owned(owned, connection)
        inspector = inspect(connection)
        foreign_keys = inspector.get_foreign_keys("customer_service_orders", schema="public")
        assert {
            (fk["constrained_columns"][0], fk["referred_table"], fk["options"].get("ondelete"))
            for fk in foreign_keys
        } == {("booking_id", "bookings", "CASCADE"), ("legacy_order_id", "orders", "CASCADE")}
        assert {index["name"] for index in inspector.get_indexes("customer_service_orders")} >= {
            "ix_customer_service_orders_client_id",
            "ix_customer_service_orders_company_id",
        }
        cases = [
            (None, None, "23514"),
            (late_booking, late_order, "23514"),
            (booking, None, "23505"),
            (None, order, "23505"),
            (2**31 - 1, None, "23503"),
            (None, 2**31 - 1, "23503"),
        ]
        for bid, oid, sqlstate in cases:
            with pytest.raises(IntegrityError) as error, connection.begin_nested():
                connection.execute(
                    text(
                        "INSERT INTO public.customer_service_orders "
                        "(id, booking_id, legacy_order_id, client_id) "
                        "VALUES (:id, :bid, :oid, :uid)"
                    ),
                    {"id": uuid4().hex, "bid": bid, "oid": oid, "uid": user_id},
                )
            assert error.value.orig.pgcode == sqlstate


def check_downgrade_guard(owned, reason):
    result = run_alembic(owned, "downgrade", F3, check=False)
    assert result.returncode != 0 and reason in result.stderr, result.stderr
    assert schema_ready(owned.engine)


def test_lf045_synthetic_f3_restore_and_g1_reconciliation(pg_sandbox, tmp_path):
    dump_tool, restore_tool = shutil.which("pg_dump"), shutil.which("pg_restore")
    if not dump_tool or not restore_tool:
        pytest.skip("Native PostgreSQL pg_dump and pg_restore must be on PATH")
    admin = admin_configuration()
    active = identity_from_environment()
    if admin is None or active is None or admin.set(database=active[0].database) != active[0]:
        raise SafetyError("Restore databases must use the same explicitly owned loopback cluster")

    config = Config(str(BACKEND / "alembic.ini"))
    config.set_main_option("script_location", str(BACKEND / "alembic"))
    graph = ScriptDirectory.from_config(config)
    revision = graph.get_revision(G1)
    assert graph.get_heads() == [G1] and revision.down_revision == F3

    with OwnedPostgres(admin) as source, OwnedPostgres(admin) as target:
        run_alembic(source, "upgrade", F3)
        expected, (user_id, photographer_id, studio_id, ambiguous_id) = seed_history(source)
        before = snapshot(source)
        assert before["revision"] == F3 and not schema_ready(source.engine)

        archive = tmp_path / "lf045-synthetic-f3.dump"
        try:
            native_tool(dump_tool, source, "--format=custom", "--file", str(archive))
            with archive.open("rb") as stream:
                digest = hashlib.file_digest(stream, "sha256").hexdigest()
            archive_bytes = archive.stat().st_size
            native_tool(
                restore_tool,
                target,
                "--no-owner",
                "--no-privileges",
                "--no-comments",
                "--exit-on-error",
                "--single-transaction",
                str(archive),
            )
        finally:
            archive.unlink(missing_ok=True)
        assert snapshot(target) == before
        assert not schema_ready(target.engine)

        started = monotonic()
        run_alembic(target, "upgrade", G1)
        migration_ms = round((monotonic() - started) * 1000)
        upgraded = snapshot(target)
        assert upgraded.pop("revision") == G1 and schema_ready(target.engine)
        new_rows = upgraded["rows"]
        assert set(new_rows) == set(before["rows"]) | COMPANION_TABLES
        assert not new_rows["studio_public_logos"]
        for table in COMPANION_TABLES:
            del new_rows[table]
        upgraded["columns"] = [
            column for column in upgraded["columns"] if column.table_name not in COMPANION_TABLES
        ]
        legacy_sequence_names = {row.sequencename for row in before["sequences"]}
        added_sequences = {
            row.sequencename for row in upgraded["sequences"]
        } - legacy_sequence_names
        # PostgreSQL may generate a SERIAL sequence for the new integer logo key.
        assert added_sequences <= {"studio_public_logos_company_id_seq"}
        upgraded["sequences"] = [
            row for row in upgraded["sequences"] if row.sequencename in legacy_sequence_names
        ]
        assert upgraded == {key: value for key, value in before.items() if key != "revision"}
        original = services(target)
        assert {key: row[1:] for key, row in original.items()} == expected
        assert all(re.fullmatch(r"[0-9a-f]{32}", row[0]) for row in original.values())
        with Session(target.engine) as db:
            verify_owned(target, db.connection())
            customer = db.get(User, user_id)
            conflict = get_service(db, customer, original[(ambiguous_id, None)][0])
            assert conflict["status"] == "LINK_REVIEW_REQUIRED"
            assert conflict["production_order_id"] is None and conflict["actions"] == []

            # Simulate old application writes to f3 tables after the g1 backfill.
            booking = old_booking(user_id, photographer_id, studio_id, status="pending")
            order = Order(
                booking_id=2**31 - 2,
                client_id=user_id,
                photographer_id=photographer_id,
                status="WAITING_UPLOAD",
            )
            db.add_all([booking, order])
            db.flush()
            late_booking, late_order = booking.id, order.id
            db.commit()
        assert services(target) == original
        check_anchor_constraints(target, original, late_booking, late_order, user_id)

        # A conflicting writer must cause a bounded failure without partial registration.
        with target.engine.begin() as holder:
            verify_owned(target, holder)
            holder.execute(text("LOCK TABLE public.customer_service_orders IN ROW EXCLUSIVE MODE"))
            with pytest.raises(OperationalError) as error, target.engine.begin() as waiter:
                verify_owned(target, waiter)
                waiter.execute(text("SET LOCAL lock_timeout = '200ms'"))
                revision.module.backfill(waiter)
            assert error.value.orig.pgcode == "55P03"
        assert services(target) == original

        started = monotonic()
        with target.engine.begin() as connection:
            verify_owned(target, connection)
            revision.module.backfill(connection)
        backfill_ms = round((monotonic() - started) * 1000)
        reconciled = services(target)
        assert set(reconciled) - set(original) == {(late_booking, None), (None, late_order)}
        assert all(reconciled[key] == row for key, row in original.items())
        assert reconciled[(late_booking, None)][1:] == (user_id, studio_id)
        assert reconciled[(None, late_order)][1:] == (user_id, None)
        with target.engine.begin() as connection:
            verify_owned(target, connection)
            revision.module.backfill(connection)
        assert services(target) == reconciled

        check_downgrade_guard(target, "Service identities exist")
        assert services(target) == reconciled
        with target.engine.begin() as connection:
            verify_owned(target, connection)
            # Remove only this test's registrations to exercise the independent logo guard.
            connection.execute(text("DELETE FROM public.customer_service_orders"))
            connection.execute(
                text(
                    "INSERT INTO public.studio_public_logos "
                    "(company_id, storage_key, digest, mime, size_bytes) "
                    "VALUES (:id, 'synthetic/logo.png', :digest, 'image/png', 12)"
                ),
                {"id": studio_id, "digest": "5" * 64},
            )
        check_downgrade_guard(target, "Public logos exist")
        with target.engine.connect() as connection:
            verify_owned(target, connection)
            assert connection.scalar(text("SELECT count(*) FROM public.studio_public_logos")) == 1
        assert snapshot(source) == before

        print(
            "LF045 synthetic evidence "
            + json.dumps(
                {
                    "server_version": before["server"],
                    "native_dump_bytes": archive_bytes,
                    "native_dump_sha256": digest,
                    "f3_tables_compared": len(before["rows"]),
                    "f3_nonempty_tables": sum(bool(rows) for rows in before["rows"].values()),
                    "f3_sequences_compared": len(before["sequences"]),
                    "uuid_anchors_migrated": len(original),
                    "uuid_anchors_reconciled": len(reconciled),
                    "f3_to_g1_ms": migration_ms,
                    "backfill_ms": backfill_ms,
                    "lock_timeout_sqlstate": "55P03",
                },
                sort_keys=True,
            )
        )
