"""One synthetic booking, one photo, CAS conflict, retouch and small final delivery.

Import-only: no default URL, JWT issuance, database connection or fixture provisioning.
Caller must verify target ownership, resource gates and scoped write authorization.
"""

import io
import secrets

from .common import Refused
from .smoke_test import verify_media


def workflow(http, ids, headers):
    from PIL import Image

    photographer, a, b = headers
    key = "SYNTHETIC_S1RD_" + secrets.token_hex(8)
    for user_id, h in zip(ids, headers):
        if http.call("GET", "/api/v1/auth/me", headers=h).json()["id"] != user_id:
            raise Refused("ME_IDENTITY_MISMATCH")
    booking = http.call(
        "POST",
        "/api/v1/bookings",
        201,
        headers={**a, "Idempotency-Key": key},
        json={
            "shoot_type": "SYNTHETIC_S1RD",
            "contact_info": "SYNTHETIC_NO_NOTIFICATION",
            "photographer_id": ids[0],
        },
    ).json()
    http.call(
        "PATCH",
        f"/api/v1/bookings/{booking['id']}/confirm",
        headers=photographer,
        json={"photographer_id": ids[0]},
    )
    orders = http.call("GET", "/api/v1/customer/orders", headers=a).json()["items"]
    order = next(o["id"] for o in orders if o["booking"]["id"] == booking["id"])
    base = f"/api/v1/customer/orders/{order}"
    http.call("GET", base, 403, headers=b)
    for status in ("WAITING_SHOOT", "WAITING_UPLOAD"):
        http.call(
            "PATCH",
            f"/api/v1/orders/{order}/status",
            headers=photographer,
            json={"target_status": status, "action": "SYNTHETIC_S1RD"},
        )
    buf = io.BytesIO()
    Image.new("RGB", (640, 360), (32, 78, 98)).save(buf, "JPEG")
    source = buf.getvalue()
    if len(source) > 64 * 1024:
        raise Refused("SYNTHETIC_IMAGE_BUDGET")
    upload = {"file": ("SYNTHETIC_S1RD.jpg", source, "image/jpeg")}
    photo = http.call(
        "POST",
        f"/api/v1/orders/{order}/photos",
        201,
        headers=photographer,
        files=upload,
    ).json()["photo"]["id"]
    http.call(
        "PATCH",
        f"/api/v1/orders/{order}/status",
        headers=photographer,
        json={"target_status": "WAITING_REVIEW", "action": "SYNTHETIC_S1RD"},
    )
    http.call(
        "POST",
        f"/api/v1/orders/{order}/selection-set",
        201,
        headers=photographer,
        json={"photo_ids": [photo], "max_select": 1},
    )
    state = http.call("GET", base + "/selection", headers=a).json()
    first = http.call(
        "PUT",
        base + "/selection",
        headers=a,
        json={"expected_revision": state["revision"], "selected_photo_ids": [photo]},
    ).json()
    conflict = http.call(
        "PUT",
        base + "/selection",
        409,
        headers=a,
        json={"expected_revision": state["revision"], "selected_photo_ids": []},
    ).json()
    if conflict["detail"]["current"]["revision"] != first["revision"]:
        raise Refused("CAS_CONFLICT_RESPONSE_MISMATCH")
    reviewed = http.call("GET", base + "/selection", headers=a).json()
    # Explicit synthetic review keeps the chosen photo. Do not auto-write a merge.
    final = http.call(
        "POST",
        base + "/selection/submit",
        headers=a,
        json={"expected_revision": reviewed["revision"]},
    ).json()
    if final["status"] != "submitted":
        raise Refused("SELECTION_NOT_SUBMITTED")
    task = http.call(
        "GET", f"/api/v1/orders/{order}/retouch-tasks", headers=photographer
    ).json()[0]
    http.call(
        "POST",
        f"/api/v1/retouch-tasks/{task['id']}/versions",
        201,
        headers=photographer,
        files=upload,
    )
    http.call(
        "PATCH",
        f"/api/v1/retouch-tasks/{task['id']}/status",
        headers=a,
        json={"status": "confirmed"},
    )
    http.call("POST", f"/api/v1/orders/{order}/confirm-retouch", headers=a)
    delivery = http.call(
        "POST",
        f"/api/v1/orders/{order}/delivery",
        201,
        headers=photographer,
        files=upload,
    ).json()
    listed = http.call("GET", base + "/deliveries", headers=a).json()
    if delivery["id"] not in [d["id"] for d in listed["items"]]:
        raise Refused("DELIVERY_LIST_MISMATCH")
    payload = {"kind": "delivery", "media_id": delivery["id"], "variant": "download"}
    grant = http.call(
        "POST", "/api/v1/customer/media-grants", 201, headers=a, json=payload
    ).json()["token"]
    http.call("POST", "/api/v1/customer/media-grants", 403, headers=b, json=payload)
    downloaded = http.call(
        "GET",
        "/api/v1/customer/media",
        headers={"Authorization": "MediaGrant " + grant},
    )
    media = verify_media(downloaded, source)
    return {
        "status": "PASS",
        "scope": "SYNTHETIC_BOUNDED_BACKEND_HTTP_ONLY",
        "requests": http.records,
        "formalDownload": media,
        "sourceSHAEqual": True,
        "ids": {"order": order, "delivery": delivery["id"]},
    }
