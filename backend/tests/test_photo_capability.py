"""Independent photographer capability at real media and workflow boundaries."""

from pathlib import Path
from types import SimpleNamespace

import pytest
from sqlalchemy import event

from app.core.database import SessionLocal, engine
from app.core.exceptions import ForbiddenException
from app.core.security import create_access_token
from app.models.analysis import AnalysisResult
from app.models.company import Company, CompanyMembership
from app.models.order import Order
from app.models.photo import Photo
from app.models.photo_asset_annotation import PhotoAssetAnnotation
from app.models.retouch import RetouchTask, RetouchVersion
from app.models.user import User
from app.services.photo_access import require_order_access
from app.services.photo_annotation import authorize_batch
from app.services.storage import get_storage


def auth(user):
    token = create_access_token(str(user.id), extra={"role": user.role})
    return {"Authorization": "Bearer " + token}


@pytest.fixture
def capability_case():
    with SessionLocal() as db:
        manager, photographer, staff, platform, customer, outsider = [
            User(name=name, role=role)
            for name, role in [
                ("manager", "photographer"),
                ("photographer", "photographer"),
                ("staff", "photographer"),
                ("platform", "admin"),
                ("customer", "client"),
                ("outsider", "photographer"),
            ]
        ]
        db.add_all([manager, photographer, staff, platform, customer, outsider])
        db.flush()
        company = Company(
            name="Capability studio",
            normalized_name="capability studio",
            founder_user_id=manager.id,
            status="approved",
        )
        db.add(company)
        db.flush()
        members = [
            CompanyMembership(
                company_id=company.id,
                user_id=user.id,
                role=role,
                status="active",
                is_photographer=capability,
            )
            for user, role, capability in [
                (manager, "company_admin", False),
                (photographer, "photographer", True),
                (staff, "staff", False),
            ]
        ]
        db.add_all(members)
        order = Order(
            booking_id=1,
            company_id=company.id,
            client_id=customer.id,
            photographer_id=photographer.id,
            status="WAITING_REVIEW",
        )
        db.add(order)
        db.flush()
        sample = (Path(__file__).parent / "fixtures/grace_hopper.jpg").read_bytes()
        key = get_storage().save("portrait.jpg", sample, "image/jpeg")
        photo = Photo(
            order_id=order.id,
            filename="portrait.jpg",
            storage_key=key,
            mime="image/jpeg",
            size_bytes=len(sample),
        )
        db.add(photo)
        db.flush()
        analysis = AnalysisResult(photo_id=photo.id)
        task = RetouchTask(order_id=order.id, photo_id=photo.id)
        db.add_all([analysis, task])
        db.commit()
        yield SimpleNamespace(
            db=db,
            manager=manager,
            photographer=photographer,
            staff=staff,
            platform=platform,
            customer=customer,
            outsider=outsider,
            company=company,
            member=members[0],
            order=order,
            photo=photo,
            analysis=analysis,
            task=task,
            sample=sample,
        )


@pytest.mark.parametrize("actor", ["manager", "staff", "platform", "outsider"])
def test_every_photo_write_boundary_rejects_missing_capability(client, capability_case, actor):
    case = capability_case
    headers = auth(getattr(case, actor))
    oid, pid = case.order.id, case.photo.id
    operations = [
        ("post", f"/orders/{oid}/photos", {"files": {"file": ("x.jpg", b"x", "image/jpeg")}}),
        ("delete", f"/orders/{oid}/photos/{pid}", {}),
        ("patch", f"/analysis/{case.analysis.id}/review", {"json": {"final_decision": "keep"}}),
        ("post", f"/photos/{pid}/export", {"json": {"edit": {"schema_version": 1}}}),
        (
            "put",
            f"/photos/{pid}/edit-draft",
            {
                "json": {
                    "parameters": {"schema_version": 1},
                    "expected_revision": 0,
                    "expected_source_sha256": "0" * 64,
                }
            },
        ),
        (
            "post",
            "/photos/annotations/batch",
            {
                "json": {
                    "items": [{"photo_id": pid, "expected_revision": 0}],
                    "changes": {"rating": 3},
                }
            },
        ),
        ("post", f"/orders/{oid}/selection-set", {"json": {"photo_ids": [pid], "max_select": 1}}),
        (
            "post",
            f"/retouch-tasks/{case.task.id}/versions",
            {"files": {"file": ("x.jpg", b"x", "image/jpeg")}},
        ),
        ("patch", f"/retouch-tasks/{case.task.id}/status", {"json": {"status": "in_progress"}}),
        ("post", f"/orders/{oid}/delivery", {"files": {"file": ("x.jpg", b"x", "image/jpeg")}}),
        (
            "post",
            f"/orders/{oid}/photos/{pid}/renditions",
            {
                "json": {
                    "request_id": "00000000-0000-4000-8000-000000000001",
                    "expected_revision": 1,
                    "expected_source_sha256": "0" * 64,
                }
            },
        ),
        ("patch", f"/orders/{oid}/status", {"json": {"target_status": "WAITING_SELECTION"}}),
    ]
    for method, path, payload in operations:
        response = getattr(client, method)("/api/v1" + path, headers=headers, **payload)
        assert response.status_code == 403, (method, path, response.text)
    case.db.expire_all()
    assert case.db.get(Order, oid).status == "WAITING_REVIEW"
    assert case.db.get(Photo, pid) is not None
    assert case.db.query(PhotoAssetAnnotation).count() == 0
    assert case.db.query(RetouchVersion).count() == 0


def test_admin_capability_toggle_preserves_management_and_revokes_media_immediately(
    client, capability_case
):
    case = capability_case
    headers = auth(case.manager)
    oid, pid = case.order.id, case.photo.id
    assert client.get(f"/api/v1/orders/{oid}", headers=headers).status_code == 200
    assert client.get(f"/api/v1/photos/{pid}/preview", headers=headers).status_code == 200
    export = f"/api/v1/photos/{pid}/export"
    parameters = {"edit": {"schema_version": 1}}
    assert client.post(export, headers=headers, json=parameters).status_code == 403
    toggle = f"/api/v1/company/members/{case.member.id}/photographer"
    enabled = client.patch(toggle, headers=headers, json={"is_photographer": True})
    assert enabled.status_code == 200, enabled.text
    assert enabled.json()["role"] == "company_admin" and not enabled.json()["is_bookable"]
    output = client.post(export, headers=headers, json=parameters)
    assert output.status_code == 200 and output.content.startswith(b"\xff\xd8")
    assert (
        client.post(
            "/api/v1/photos/annotations/batch",
            headers=headers,
            json={
                "items": [{"photo_id": pid, "expected_revision": 0}],
                "changes": {"rating": 4},
            },
        ).status_code
        == 200
    )
    assert client.patch(toggle, headers=headers, json={"is_photographer": False}).status_code == 200
    assert client.post(export, headers=headers, json=parameters).status_code == 403
    assert client.get("/api/v1/company/members", headers=headers).status_code == 200
    assert client.get(f"/api/v1/orders/{oid}", headers=headers).status_code == 200


def test_photographer_assignment_and_explicit_legacy_ownership_remain_required(capability_case):
    case = capability_case
    assert require_order_access(case.db, case.order.id, case.photographer, write=True) == case.order
    other = Order(
        booking_id=2,
        company_id=case.company.id,
        client_id=case.customer.id,
        photographer_id=case.manager.id,
        status="WAITING_UPLOAD",
    )
    legacy = Order(
        booking_id=3,
        company_id=None,
        client_id=case.customer.id,
        photographer_id=case.photographer.id,
        status="WAITING_UPLOAD",
    )
    case.db.add_all([other, legacy])
    case.db.commit()
    with pytest.raises(ForbiddenException):
        require_order_access(case.db, other.id, case.photographer, write=True)
    assert require_order_access(case.db, legacy.id, case.photographer, write=True).id == legacy.id
    with pytest.raises(ForbiddenException):
        require_order_access(case.db, legacy.id, case.manager, write=True)


def test_management_transitions_and_rendition_read_do_not_require_photo_capability(
    client, capability_case
):
    case = capability_case
    headers = auth(case.manager)
    case.order.status = "WAITING_SHOOT"
    case.db.commit()
    progressed = client.patch(
        f"/api/v1/orders/{case.order.id}/status",
        headers=headers,
        json={"target_status": "WAITING_UPLOAD"},
    )
    assert progressed.status_code == 200, progressed.text
    assert (
        client.get(f"/api/v1/orders/{case.order.id}/renditions", headers=headers).status_code == 200
    )
    case.db.refresh(case.member)
    assert case.member.role == "company_admin" and not case.member.is_photographer


def test_assigned_photographer_can_complete_photo_and_publication_operations(
    client, capability_case
):
    case = capability_case
    headers = auth(case.photographer)
    oid, pid = case.order.id, case.photo.id
    assert (
        client.patch(
            f"/api/v1/analysis/{case.analysis.id}/review",
            headers=headers,
            json={"final_decision": "keep"},
        ).status_code
        == 200
    )
    assert (
        client.post(
            f"/api/v1/orders/{oid}/selection-set",
            headers=headers,
            json={"photo_ids": [pid], "max_select": 1},
        ).status_code
        == 201
    )
    case.db.refresh(case.order)
    case.order.status = "WAITING_RETOUCH"
    case.db.commit()
    assert (
        client.patch(
            f"/api/v1/retouch-tasks/{case.task.id}/status",
            headers=headers,
            json={"status": "in_progress"},
        ).status_code
        == 200
    )
    version = client.post(
        f"/api/v1/retouch-tasks/{case.task.id}/versions",
        headers=headers,
        files={"file": ("retouched.jpg", case.sample, "image/jpeg")},
    )
    assert version.status_code == 201, version.text
    case.db.refresh(case.order)
    case.order.status = "WAITING_DELIVERY"
    case.db.commit()
    delivered = client.post(
        f"/api/v1/orders/{oid}/delivery",
        headers=headers,
        files={"file": ("finished.jpg", case.sample, "image/jpeg")},
    )
    assert delivered.status_code == 201, delivered.text
    assert (
        client.get(f"/api/v1/orders/{oid}/delivery", headers=auth(case.customer)).status_code == 200
    )


def test_capability_batch_stays_bounded_and_rejects_whole_mixed_batch(capability_case):
    case = capability_case
    case.member.is_photographer = True
    case.db.add_all(
        [
            Photo(order_id=case.order.id, filename=str(i), storage_key="x", size_bytes=1)
            for i in range(99)
        ]
    )
    case.db.commit()
    ids = [row.id for row in case.db.query(Photo).all()]
    # Materialize the principal so query count measures the actual authorization.
    assert case.manager.role == "photographer"
    queries = []

    def capture(_connection, _cursor, statement, *_args):
        queries.append(statement)

    event.listen(engine, "before_cursor_execute", capture)
    try:
        authorize_batch(case.db, ids, case.manager)
    finally:
        event.remove(engine, "before_cursor_execute", capture)
    assert len(queries) == 2
    with pytest.raises(ForbiddenException):
        authorize_batch(case.db, [ids[0], 999999], case.manager)
    case.member.is_photographer = False
    case.db.commit()
    with pytest.raises(ForbiddenException):
        authorize_batch(case.db, ids, case.manager)
