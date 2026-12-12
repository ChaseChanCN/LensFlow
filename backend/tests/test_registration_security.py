"""Public registration cannot select privilege or revive unverified email identities."""

import secrets

import pytest

from app.core.database import SessionLocal
from app.core.exceptions import ConflictException
from app.core.security import hash_password
from app.models.sms_auth import PhoneIdentity
from app.models.user import User
from app.services.customer_workflow import utcnow
from scripts.create_admin import AdminInput, provision_admin


@pytest.mark.parametrize("role", ["photographer", "admin", "system", "Admin", "", 1, True])
def test_public_registration_rejects_privileged_or_invalid_roles(client, role):
    response = client.post(
        "/api/v1/auth/register",
        json={
            "email": "attack@test.com",
            "name": "Test",
            "password": secrets.token_urlsafe(24),
            "role": role,
        },
    )
    assert response.status_code == 422
    with SessionLocal() as db:
        assert db.query(User).count() == 0


@pytest.mark.parametrize("role", ["client", None])
def test_email_only_signup_is_forbidden_without_creating_an_identity(client, role):
    payload = {
        "email": "ordinary@test.com",
        "name": "Test",
        "password": secrets.token_urlsafe(24),
        "role": role,
    }
    expected = 422 if role is None else 403
    assert client.post("/api/v1/auth/register", json=payload).status_code == expected
    assert (
        client.post(
            "/api/v1/auth/login", json={"email": payload["email"], "password": payload["password"]}
        ).status_code
        == 401
    )
    with SessionLocal() as db:
        assert db.query(User).count() == db.query(PhoneIdentity).count() == 0


def test_operator_admin_requires_trusted_phone_before_password_login(client):
    password = secrets.token_urlsafe(24)
    phone = "+8613800138000"
    with SessionLocal() as db:
        request = AdminInput(phone=phone)
        with pytest.raises(ConflictException):
            provision_admin(db, request)
        user = User(
            email="operator@test.com",
            name="Operator",
            role="client",
            password_hash=hash_password(password),
            phone=phone,
        )
        db.add(user)
        db.commit()
        user_id = user.id
        with pytest.raises(ConflictException):
            provision_admin(db, request)
    # Historical operator email is unverified; shell provisioning is not mailbox ownership.
    assert (
        client.post(
            "/api/v1/auth/login", json={"email": "operator@test.com", "password": password}
        ).status_code
        == 401
    )
    with SessionLocal() as db:
        db.add(
            PhoneIdentity(
                phone="+8613800138000",
                user_id=user_id,
                verified_at=utcnow(),
                verification_method="trusted_migration",
            )
        )
        db.commit()
        promoted = provision_admin(db, request)
        assert promoted.id == user_id and promoted.role == "admin"
        with pytest.raises(ConflictException):
            provision_admin(db, request)
    response = client.post(
        "/api/v1/auth/login", json={"identifier": "13800138000", "password": password}
    )
    assert response.status_code == 200
    assert response.json()["user"]["id"] == user_id and response.json()["user"]["role"] == "admin"
