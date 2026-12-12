"""Isolated coverage for the external one-account deployment operator helper."""

import importlib.util
from pathlib import Path

import pytest

from app.core.database import SessionLocal
from app.core.security import verify_password
from app.models.user import User

spec = importlib.util.spec_from_file_location(
    "m2_r1_admin_operator",
    Path(__file__).resolve().parents[2] / "deploy/m2-r1/provision_staging_admin.py",
)
operator = importlib.util.module_from_spec(spec)
spec.loader.exec_module(operator)


@pytest.mark.parametrize(
    "payload",
    [
        {},
        {"confirmEmail": "other@lensflow.icu", "password": "a" * 40},
        {"confirmEmail": operator.EMAIL, "password": "short"},
        {"confirmEmail": operator.EMAIL, "password": 12345},
        {"confirmEmail": operator.EMAIL, "password": "a" * 73},
        {"confirmEmail": operator.EMAIL, "password": "a" * 40, "role": "admin"},
    ],
)
def test_operator_rejects_wrong_identity_or_password(payload):
    with pytest.raises(ValueError):
        operator.validate_payload(payload)


def test_operator_adds_exactly_one_admin_preserving_existing_account():
    password = "independent_random_password_for_test_123"
    assert (
        operator.validate_payload({"confirmEmail": operator.EMAIL, "password": password})
        == password
    )
    with SessionLocal() as db:
        original = User(
            email="existing@test.com", name="Existing", role="client", password_hash="unchanged"
        )
        db.add(original)
        db.commit()
        original_id = original.id
        created = operator.provision(db, password)
        assert db.query(User).count() == 2
        admin = db.get(User, created)
        assert admin.email == operator.EMAIL and admin.name == operator.NAME
        assert admin.role == "admin" and admin.is_active
        assert verify_password(password, admin.password_hash)
        db.refresh(original)
        assert (original.id, original.role, original.password_hash) == (
            original_id,
            "client",
            "unchanged",
        )
        with pytest.raises(ValueError, match="ADMIN_EMAIL_ALREADY_EXISTS"):
            operator.provision(db, "another_independent_password_for_test_123")
        db.refresh(admin)
        assert verify_password(password, admin.password_hash)
        assert db.query(User).count() == 2


def test_operator_never_promotes_an_existing_client_with_target_email():
    with SessionLocal() as db:
        user = User(
            email=operator.EMAIL, name="Existing client", role="client", password_hash="untouched"
        )
        db.add(user)
        db.commit()
        with pytest.raises(ValueError, match="ADMIN_EMAIL_ALREADY_EXISTS"):
            operator.provision(db, "independent_random_password_for_test_123")
        db.refresh(user)
        assert (user.role, user.password_hash, user.name) == (
            "client",
            "untouched",
            "Existing client",
        )
        assert db.query(User).count() == 1
