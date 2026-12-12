"""A committed upload must not keep a pool slot while its background writer runs."""

from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event, select
from sqlalchemy.orm import sessionmaker

from app.api.v1 import photos
from app.core.database import get_db
from app.core.security import create_access_token
from app.main import app
from app.models.analysis import AnalysisResult
from app.models.base import Base
from app.models.booking import Booking
from app.models.order import Order
from app.models.user import User
from tests.media_fixtures import SAMPLE


def test_upload_releases_request_connection_before_background_analysis(tmp_path, monkeypatch):
    # One bounded slot makes the existing request/background overlap deterministic.
    # The database is inside the fail-closed pytest sandbox, never development data.
    engine = create_engine(
        f"sqlite:///{tmp_path / 'one-slot.sqlite'}",
        connect_args={"check_same_thread": False},
        pool_size=1,
        max_overflow=0,
        pool_timeout=0.2,
    )
    event.listen(
        engine, "connect", lambda connection, _: connection.execute("PRAGMA foreign_keys=ON")
    )
    sessions = sessionmaker(bind=engine, autoflush=False)
    Base.metadata.create_all(engine)
    try:
        with sessions() as db:
            owner = User(
                email="owner@test.com",
                name="Pool owner",
                role="photographer",
                password_hash="unused",
            )
            customer = User(
                email="client@test.com", name="Pool client", role="client", password_hash="unused"
            )
            db.add_all([owner, customer])
            db.flush()
            booking = Booking(
                client_id=customer.id,
                photographer_id=owner.id,
                shoot_type="pool-test",
                contact_info="synthetic",
                status="confirmed",
            )
            db.add(booking)
            db.flush()
            order = Order(
                booking_id=booking.id,
                client_id=customer.id,
                photographer_id=owner.id,
                status="WAITING_UPLOAD",
            )
            db.add(order)
            db.commit()
            order_id, owner_id = order.id, owner.id

        def request_session():
            with sessions() as db:
                yield db

        app.dependency_overrides[get_db] = request_session
        monkeypatch.setattr(photos, "SessionLocal", sessions)
        headers = {"Authorization": "Bearer " + create_access_token(str(owner_id))}
        with TestClient(app) as client:
            response = client.post(
                f"/api/v1/orders/{order_id}/photos",
                headers=headers,
                files={"file": ("real-jpeg.jpg", SAMPLE.read_bytes(), "image/jpeg")},
            )
            assert response.status_code == 201
            photo_id = response.json()["photo"]["id"]
            assert (
                client.get(f"/api/v1/photos/{photo_id}/analysis", headers=headers).status_code
                == 200
            )
            assert (
                client.get(f"/api/v1/orders/{order_id}/photos/catalog", headers=headers).status_code
                == 200
            )
        with sessions() as db:
            analysis = db.scalar(select(AnalysisResult).where(AnalysisResult.photo_id == photo_id))
            assert analysis is not None and analysis.sharpness_score is not None
        assert engine.pool.checkedout() == 0
    finally:
        app.dependency_overrides.pop(get_db, None)
        engine.dispose()
