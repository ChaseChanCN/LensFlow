"""Real HTTP synthetic workflow shared by local and container acceptance."""

import hashlib
import io
import struct
import time

from PIL import Image


def synthetic_jpeg(size=6 * 1024 * 1024):
    image = Image.new("RGB", (2400, 1800), (32, 78, 98))
    buf = io.BytesIO()
    image.save(buf, "JPEG", quality=95)
    raw = buf.getvalue()
    need = size - len(raw)
    comments = []
    while need:
        length = min(65537, need)
        if 0 < need - length < 4:
            length -= 4 - (need - length)
        assert length >= 4
        comments.append(
            b"\xff\xfe" + struct.pack(">H", length - 2) + b"\0" * (length - 4)
        )
        need -= length
    return raw[:-2] + b"".join(comments) + raw[-2:]


def workflow(http, ids, headers):
    records = []

    def call(method, path, expected=200, **kw):
        start = time.monotonic()
        response = http.request(method, path, **kw)
        records.append(
            {
                "method": method,
                "endpoint": path.split("?")[0],
                "status": response.status_code,
                "duration_ms": round((time.monotonic() - start) * 1000, 2),
                "bytes": len(response.content),
                "redirect": response.is_redirect,
            }
        )
        if response.status_code != expected:
            raise AssertionError(
                f"{method} {path.split('?')[0]} expected {expected}, got {response.status_code}"
            )
        assert not response.is_redirect
        return response

    photographer, a, b = headers
    for i, h in zip(ids, headers):
        assert call("GET", "/api/v1/auth/me", headers=h).json()["id"] == i
    assert call("GET", "/health").json()["env"] == "staging"
    call("GET", "/ready")
    call("GET", "/docs", 404)
    call("GET", "/openapi.json", 404)
    body = {
        "shoot_type": "SYNTHETIC_S1",
        "contact_info": "SYNTHETIC_NO_NOTIFICATION",
        "photographer_id": ids[0],
    }
    key = {**a, "Idempotency-Key": "SYNTHETIC_S1_WORKFLOW"}
    booking = call("POST", "/api/v1/bookings", 201, headers=key, json=body).json()
    assert (
        call("POST", "/api/v1/bookings", 201, headers=key, json=body).json()["id"]
        == booking["id"]
    )
    call(
        "POST",
        "/api/v1/bookings",
        409,
        headers=key,
        json={**body, "shoot_type": "different"},
    )
    call(
        "PATCH",
        f"/api/v1/bookings/{booking['id']}/confirm",
        headers=photographer,
        json={"photographer_id": ids[0]},
    )
    orders = call("GET", "/api/v1/customer/orders", headers=a).json()["items"]
    order = next(x for x in orders if x["booking"]["id"] == booking["id"])["id"]
    customer = f"/api/v1/customer/orders/{order}"
    call("GET", customer, 403, headers=b)

    def transition(target):
        return call(
            "PATCH",
            f"/api/v1/orders/{order}/status",
            headers=photographer,
            json={"target_status": target, "action": "SYNTHETIC_S1_WORKFLOW"},
        )

    transition("WAITING_SHOOT")
    transition("WAITING_UPLOAD")
    buf = io.BytesIO()
    Image.new("RGB", (640, 360), (32, 78, 98)).save(buf, "JPEG")
    photo_bytes = buf.getvalue()
    photos = []
    for i in range(3):
        r = call(
            "POST",
            f"/api/v1/orders/{order}/photos",
            201,
            headers=photographer,
            files={"file": (f"SYNTHETIC_S1_{i}.jpg", photo_bytes, "image/jpeg")},
        )
        photos.append(r.json()["photo"]["id"])
    transition("WAITING_REVIEW")
    call(
        "POST",
        f"/api/v1/orders/{order}/selection-set",
        201,
        headers=photographer,
        json={"photo_ids": photos[:2], "max_select": 2},
    )
    assert len(call("GET", customer + "/photos", headers=a).json()["items"]) == 2

    def grant(kind, media_id, variant, h=a, expected=201):
        data = {"kind": kind, "media_id": media_id, "variant": variant}
        if variant in {"thumbnail", "preview"}:
            data["size"] = 256 if variant == "thumbnail" else 1024
        r = call(
            "POST", "/api/v1/customer/media-grants", expected, headers=h, json=data
        )
        return r.json()["token"] if expected == 201 else None

    grant("photo", photos[2], "preview", expected=404)
    grant("photo", photos[0], "preview", h=b, expected=403)
    media = []
    for variant in ["thumbnail", "preview"]:
        token = grant("photo", photos[0], variant)
        r = call(
            "GET",
            "/api/v1/customer/media",
            headers={"Authorization": "MediaGrant " + token},
        )
        assert r.headers["content-type"].startswith("image/jpeg")
        assert int(r.headers["content-length"]) == len(r.content)
        assert (
            "no-store" in r.headers["cache-control"]
            and "Authorization" in r.headers["vary"]
        )
        assert r.headers["x-content-type-options"] == "nosniff"
        assert r.content.startswith(b"\xff\xd8\xff")
        media.append(
            {
                "variant": variant,
                "bytes": len(r.content),
                "sha256": hashlib.sha256(r.content).hexdigest(),
                "contentType": r.headers["content-type"],
                "cacheControl": r.headers["cache-control"],
                "vary": r.headers["vary"],
                "nosniff": r.headers["x-content-type-options"],
            }
        )
        call(
            "GET",
            "/api/v1/customer/media?_wx_redirect=1",
            422,
            headers={"Authorization": "MediaGrant " + token},
        )
    call("GET", "/api/v1/customer/media", 401)
    call(
        "GET",
        "/api/v1/customer/media",
        401,
        headers={"Authorization": "MediaGrant invalid.synthetic"},
    )
    state = call("GET", customer + "/selection", headers=a).json()
    first = call(
        "PUT",
        customer + "/selection",
        headers=a,
        json={
            "expected_revision": state["revision"],
            "selected_photo_ids": [photos[0]],
        },
    ).json()
    assert first["revision"] == state["revision"] + 1
    conflict = call(
        "PUT",
        customer + "/selection",
        409,
        headers=a,
        json={
            "expected_revision": state["revision"],
            "selected_photo_ids": [photos[1]],
        },
    ).json()
    assert conflict["detail"]["current"]["selected_photo_ids"] == [photos[0]]
    current = call("GET", customer + "/selection", headers=a).json()
    # Explicit simulated user review accepts X and Y; never automatic conflict overwrite.
    merged = call(
        "PUT",
        customer + "/selection",
        headers=a,
        json={
            "expected_revision": current["revision"],
            "selected_photo_ids": photos[:2],
        },
    ).json()
    assert set(merged["selected_photo_ids"]) == set(photos[:2])
    final = call(
        "POST",
        customer + "/selection/submit",
        headers=a,
        json={"expected_revision": merged["revision"]},
    ).json()
    assert final["status"] == "submitted"
    assert (
        call(
            "POST",
            customer + "/selection/submit",
            headers=a,
            json={"expected_revision": merged["revision"]},
        ).json()
        == final
    )
    assert call("GET", customer, headers=a).json()["status"] == "WAITING_RETOUCH"
    tasks = call(
        "GET", f"/api/v1/orders/{order}/retouch-tasks", headers=photographer
    ).json()
    assert len(tasks) == 2
    for task in tasks:
        call(
            "POST",
            f"/api/v1/retouch-tasks/{task['id']}/versions",
            201,
            headers=photographer,
            files={"file": ("SYNTHETIC_RETOUCH.jpg", photo_bytes, "image/jpeg")},
        )
    for task in tasks:
        call(
            "PATCH",
            f"/api/v1/retouch-tasks/{task['id']}/status",
            headers=a,
            json={"status": "confirmed"},
        )
    call("POST", f"/api/v1/orders/{order}/confirm-retouch", headers=a)
    source = synthetic_jpeg()
    delivery = call(
        "POST",
        f"/api/v1/orders/{order}/delivery",
        201,
        headers=photographer,
        files={"file": ("SYNTHETIC_FINAL_6MiB.jpg", source, "image/jpeg")},
    ).json()
    listed = call("GET", customer + "/deliveries", headers=a).json()
    assert len(listed["items"]) == 1
    token = grant("delivery", delivery["id"], "download")
    downloaded = call(
        "GET",
        "/api/v1/customer/media",
        headers={"Authorization": "MediaGrant " + token},
    )
    assert downloaded.content == source
    assert len(source) == 6 * 1024 * 1024 and int(
        downloaded.headers["content-length"]
    ) == len(source)
    assert "attachment" in downloaded.headers["content-disposition"]
    grant("delivery", delivery["id"], "download", h=b, expected=403)
    transition("ARCHIVED")
    assert call("GET", customer, headers=a).json()["status"] == "ARCHIVED"
    call(
        "GET",
        "/api/v1/customer/media",
        headers={"Authorization": "MediaGrant " + token},
    )
    return {
        "status": "PASS",
        "scope": "POSTGRES_STAGING_BACKEND_E2E; synthetic identities issued by trusted fixture CLI, not live WeChat/SMS",  # noqa: E501 -- keep SQL/protocol literal intact
        "ids": {
            "users": ids,
            "booking": booking["id"],
            "order": order,
            "photos": photos,
            "delivery": delivery["id"],
            "selectionRevision": final["revision"],
        },
        "requests": records,
        "media": media,
        "formalDownload": {
            "bytes": len(source),
            "width": 2400,
            "height": 1800,
            "sha256": hashlib.sha256(source).hexdigest(),
            "sourceSHAEqual": True,
            "contentDisposition": downloaded.headers["content-disposition"],
        },
        "finalStatus": "ARCHIVED",
        "fixtureSetup": [
            "trusted CLI creates synthetic users and signs test JWTs; /auth/me is actually verified"
        ],
        "notVerified": [
            "real platform authorization",
            "actual client devices",
            "public HTTPS",
        ],
    }
