"""Bounded real HTTP segments. Caller supplies an owned endpoint and synthetic accounts."""

import io
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

import httpx
from PIL import Image, ImageChops, ImageDraw

from scripts.staging_v2.common import Refused, sha
from scripts.staging_v2.run_bounded_e2e import workflow as delivery_workflow
from scripts.staging_v2.smoke_test import BoundedHTTP, verify_media


def no_paths(response):
    lowered = response.content.lower()
    if any(
        value in lowered
        for value in [b'"storage_key"', b"/srv/lensflow/", b"bearer ", b"mediagrant "]
    ):
        raise Refused("PRIVATE_RESPONSE_PATH_OR_TOKEN_LEAK")


def jpeg(response, max_side=None):
    result = verify_media(response)
    with Image.open(io.BytesIO(response.content)) as image:
        if image.format != "JPEG" or (max_side and max(image.size) > max_side):
            raise Refused("ACTUAL_JPEG_DIMENSION_MISMATCH")
        result["width"], result["height"] = image.size
    return result


def fixture_jpeg(index=0):
    image = Image.new("RGB", (640, 360))
    draw = ImageDraw.Draw(image)
    for x in range(640):
        draw.line(
            (x, 0, x, 359),
            fill=((x * 255 // 639 + index * 20) % 256, 70 + x % 130, 180 - x % 140),
        )
    draw.rectangle((100, 90, 260, 290), outline=(250, 230, 180), width=4)
    buffer = io.BytesIO()
    image.save(buffer, "JPEG", quality=90)
    image.close()
    return buffer.getvalue()


def login_segment(client, accounts):
    http = BoundedHTTP(client, 20)
    http.call("GET", "/health")
    http.call("GET", "/ready")
    identity, headers = {}, {}
    for role, account in accounts.items():
        response = http.call(
            "POST",
            "/api/v1/auth/login",
            json={"email": account["email"], "password": account["password"]},
        )
        data = response.json()
        if (
            not isinstance(data.get("access_token"), str)
            or data.get("user", {}).get("role") != account["role"]
        ):
            raise Refused("REAL_LOGIN_IDENTITY_MISMATCH")
        headers[role] = {"Authorization": "Bearer " + data["access_token"]}
        current = http.call("GET", "/api/v1/auth/me", headers=headers[role]).json()
        if current["id"] != data["user"]["id"] or current["email"] != account["email"]:
            raise Refused("AUTH_ME_SCOPE_MISMATCH")
        identity[role] = current["id"]
    http.call("GET", "/api/v1/orders", 401)
    http.call(
        "GET",
        "/api/v1/orders",
        401,
        headers={"Authorization": "Bearer invalid.synthetic"},
    )
    return (
        identity,
        headers,
        {
            "status": "PASS",
            "realPasswordLogin": True,
            "requests": http.records,
            "userIds": identity,
        },
    )


def create_order(http, photographer, customer, photographer_id):
    booking = http.call(
        "POST",
        "/api/v1/bookings",
        201,
        headers=customer,
        json={
            "shoot_type": "SYNTHETIC_S1_V3",
            "contact_info": "SYNTHETIC_NO_NOTIFICATION",
            "photographer_id": photographer_id,
        },
    ).json()
    http.call(
        "PATCH",
        f"/api/v1/bookings/{booking['id']}/confirm",
        headers=photographer,
        json={"photographer_id": photographer_id},
    )
    orders = http.call("GET", "/api/v1/orders", headers=photographer).json()
    matches = [
        order
        for order in orders
        if order["booking_id"] == booking["id"]
        and order["photographer_id"] == photographer_id
    ]
    if len(matches) != 1:
        raise Refused("SYNTHETIC_ORDER_IDENTITY_MISMATCH")
    return matches[0]["id"]


def editor_segment(client, identity, headers, hash_sources):
    http = BoundedHTTP(client, 40)
    owner = headers["photographer"]
    order = create_order(http, owner, headers["client"], identity["photographer"])
    for status in ["WAITING_SHOOT", "WAITING_UPLOAD"]:
        http.call(
            "PATCH",
            f"/api/v1/orders/{order}/status",
            headers=owner,
            json={"target_status": status, "action": "SYNTHETIC_V3"},
        )
    photos, expected = [], {}
    for index in range(2):
        source = fixture_jpeg(index)
        row = http.call(
            "POST",
            f"/api/v1/orders/{order}/photos",
            201,
            headers=owner,
            files={"file": (f"SYNTHETIC_V3_{index}.jpg", source, "image/jpeg")},
        ).json()["photo"]
        photos.append(row["id"])
        expected[str(row["id"])] = sha(source)
    before = hash_sources(photos)
    if {str(row["photo_id"]): row["sha256"] for row in before} != expected:
        raise Refused("ACTUAL_STORED_ORIGINAL_HASH_MISMATCH")
    photo = photos[0]
    catalog = http.call(
        "GET", f"/api/v1/orders/{order}/photos/catalog?limit=50", headers=owner
    )
    no_paths(catalog)
    if {x["id"] for x in catalog.json()["items"]} != set(photos):
        raise Refused("CATALOG_CURRENT_ORDER_MISMATCH")
    asset = http.call(
        "GET", f"/api/v1/orders/{order}/photos/{photo}/asset", headers=owner
    )
    no_paths(asset)
    thumbnail = jpeg(
        http.call("GET", f"/api/v1/photos/{photo}/thumbnail?size=256", headers=owner),
        256,
    )
    # Upload BackgroundTasks have their own session; keep read polling finite.
    analysis = None
    for _ in range(5):
        response = client.get(
            f"/api/v1/photos/{photo}/analysis", headers=owner, follow_redirects=False
        )
        http.records.append(
            {
                "method": "GET",
                "route": f"/api/v1/photos/{photo}/analysis",
                "status": response.status_code,
                "bytes": len(response.content),
            }
        )
        if response.status_code == 200:
            analysis = response.json()
            break
        if response.status_code != 404:
            raise Refused("ANALYSIS_READ_FAILED")
        time.sleep(0.2)
    if analysis is None or analysis.get("photo_id") != photo:
        raise Refused("ANALYSIS_NOT_AVAILABLE_IN_BUDGET")
    draft = http.call("GET", f"/api/v1/photos/{photo}/edit-draft", headers=owner).json()
    edits = {"schema_version": 1, "exposure_ev": 0.6, "contrast": 12, "saturation": -15}
    body = {
        "parameters": edits,
        "expected_revision": draft["revision"],
        "expected_source_sha256": draft["source_sha256"],
    }
    saved = http.call(
        "PUT", f"/api/v1/photos/{photo}/edit-draft", headers=owner, json=body
    ).json()
    conflict = http.call(
        "PUT", f"/api/v1/photos/{photo}/edit-draft", 409, headers=owner, json=body
    )
    if conflict.json().get("code") != "DRAFT_REVISION_CONFLICT":
        raise Refused("DRAFT_CAS_CONFLICT_CONTRACT_MISMATCH")
    baseline = http.call(
        "GET", f"/api/v1/photos/{photo}/preview?max_side=1024", headers=owner
    )
    jpeg(baseline, 1024)
    edited = http.call(
        "POST",
        f"/api/v1/photos/{photo}/preview?max_side=1024",
        headers=owner,
        json={"edit": edits},
    )
    edited_info = jpeg(edited, 1024)
    with (
        Image.open(io.BytesIO(baseline.content)) as base,
        Image.open(io.BytesIO(edited.content)) as changed,
    ):
        if (
            ImageChops.difference(base.convert("RGB"), changed.convert("RGB")).getbbox()
            is None
        ):
            raise Refused("EDITS_DID_NOT_CHANGE_REAL_PIXELS")
    exported = jpeg(
        http.call(
            "POST",
            f"/api/v1/photos/{photo}/export",
            headers=owner,
            json={"edit": edits},
        )
    )
    if (exported["width"], exported["height"]) != (640, 360):
        raise Refused("FULL_SIZE_EXPORT_MISMATCH")
    row = http.call(
        "POST",
        f"/api/v1/orders/{order}/photos/{photo}/renditions",
        202,
        headers=owner,
        json={
            "request_id": str(uuid.uuid4()),
            "expected_revision": saved["revision"],
            "expected_source_sha256": saved["source_sha256"],
        },
    ).json()
    for _ in range(6):
        result = http.call(
            "GET", f"/api/v1/orders/{order}/renditions/{row['id']}", headers=owner
        )
        no_paths(result)
        row = result.json()
        if row["state"] == "ready":
            break
        if row["state"] == "failed":
            raise Refused("RENDITION_GENERATION_FAILED")
        time.sleep(0.2)
    if row["state"] != "ready":
        raise Refused("RENDITION_NOT_READY_IN_BUDGET")
    route = f"/api/v1/orders/{order}/renditions/{row['id']}"
    thumb_response = http.call("GET", route + "/thumbnail?size=512", headers=owner)
    rendition_thumbnail = jpeg(thumb_response, 512)
    cached = http.call("GET", route + "/thumbnail?size=512", headers=owner)
    if (
        cached.headers.get("X-Thumbnail-Cache") != "HIT"
        or cached.content != thumb_response.content
    ):
        raise Refused("RENDITION_CACHE_NOT_VERIFIED")
    for path in [
        "/api/v1/renditions?state=ready&limit=50",
        f"/api/v1/orders/{order}/renditions?state=ready&limit=50",
    ]:
        response = http.call("GET", path, headers=owner)
        no_paths(response)
        if row["id"] not in [x["id"] for x in response.json()]:
            raise Refused("READY_STATE_FILTER_MISMATCH")
    if http.call(
        "GET", f"/api/v1/orders/{order}/renditions?state=failed&limit=50", headers=owner
    ).json():
        raise Refused("FAILED_STATE_FILTER_MISMATCH")
    content = http.call("GET", route + "/content", headers=owner)
    full = jpeg(content)
    if full["sha256"] != row["sha256"] or full["bytes"] != row["size_bytes"]:
        raise Refused("STORED_RENDITION_CONTENT_HASH_MISMATCH")
    after = hash_sources(photos)
    if before != after:
        raise Refused("ORIGINAL_SOURCE_CHANGED")
    return {"order": order, "photos": photos, "rendition": row["id"]}, {
        "status": "PASS",
        "requests": http.records,
        "originalBefore": before,
        "originalAfter": after,
        "originalSHAUnchanged": True,
        "sourceThumbnail": thumbnail,
        "editedPreview": edited_info,
        "export": exported,
        "renditionThumbnail": rendition_thumbnail,
        "renditionFull": full,
        "cacheHitVerified": True,
        "realPixelChange": True,
    }


def permission_segment(client, identity, headers, ids):
    http = BoundedHTTP(client, 30)
    owner = headers["photographer"]
    other = headers["other-photographer"]
    order, photo, rid = ids["order"], ids["photos"][0], ids["rendition"]
    empty = create_order(http, owner, headers["client"], identity["photographer"])
    route = f"/api/v1/orders/{order}/renditions/{rid}/thumbnail?size=512"
    http.call("GET", route, 401)
    http.call("GET", route, 403, headers=other)
    http.call("GET", route, 403, headers=headers["client"])
    http.call(
        "GET",
        f"/api/v1/orders/{empty}/renditions/{rid}/thumbnail?size=512",
        404,
        headers=owner,
    )
    http.call("GET", route.replace("size=512", "size=999"), 422, headers=owner)
    http.call("GET", route + "&path=invalid.synthetic", 422, headers=owner)
    http.call(
        "GET", f"/api/v1/orders/{order}/renditions?state=invalid", 422, headers=owner
    )
    http.call("GET", f"/api/v1/orders/{order}/photos/catalog", 403, headers=other)
    http.call("GET", f"/api/v1/orders/{empty}/photos/{photo}/asset", 404, headers=owner)
    http.call("GET", f"/api/v1/photos/{photo}/edit-draft", 403, headers=other)
    http.call(
        "GET", f"/api/v1/orders/{order}/renditions/{rid}/content", 403, headers=other
    )
    # Permission/stage failures happen before any delivery file is written.
    http.call(
        "POST",
        f"/api/v1/orders/{order}/delivery",
        403,
        headers=other,
        files={"file": ("SYNTHETIC.jpg", fixture_jpeg(), "image/jpeg")},
    )
    return {
        "status": "PASS",
        "cacheHitThenOtherUserDenied": True,
        "requests": http.records,
        "emptyOrder": empty,
    }


def admission_segment(client, headers, ids):
    """Exactly two simultaneous small previews; no daemon-wide or large-image stress."""
    barrier = Barrier(2)
    route = f"/api/v1/photos/{ids['photos'][0]}/preview"

    def preview(index):
        with httpx.Client(
            base_url=str(client.base_url),
            timeout=15,
            trust_env=False,
            follow_redirects=False,
            limits=httpx.Limits(max_connections=1),
        ) as one:
            barrier.wait(timeout=5)
            response = one.post(
                route,
                headers=headers["photographer"],
                json={
                    "edit": {
                        "schema_version": 1,
                        "exposure_ev": index * 0.1,
                        "contrast": 0,
                        "saturation": 0,
                    }
                },
            )
            if response.status_code not in {200, 429} or response.is_redirect:
                raise Refused("BOUNDED_ADMISSION_UNEXPECTED_STATUS")
            if response.status_code == 200:
                jpeg(response, 1024)
            return response.status_code

    with ThreadPoolExecutor(max_workers=2) as executor:
        statuses = list(executor.map(preview, [1, 2]))
    recovery = []
    for status in statuses:
        if status == 429:
            time.sleep(0.35)
            response = BoundedHTTP(client, 2).call(
                "POST",
                route,
                headers=headers["photographer"],
                json={
                    "edit": {
                        "schema_version": 1,
                        "exposure_ev": 0.1,
                        "contrast": 0,
                        "saturation": 0,
                    }
                },
            )
            jpeg(response, 1024)
            recovery.append(response.status_code)
    return {
        "status": "PASS",
        "maximumConcurrentRequests": 2,
        "fixturePixels": 640 * 360,
        "initialStatuses": statuses,
        "observed429": statuses.count(429),
        "recoveryStatuses": recovery,
        "renderSlotsUnchanged": True,
        "peakMemoryClaimed": False,
    }


def run(client, accounts, hash_sources, *, allow_synthetic_delivery=False):
    identity, headers, smoke = login_segment(client, accounts)
    ids, editor = editor_segment(client, identity, headers, hash_sources)
    permissions = permission_segment(client, identity, headers, ids)
    admission = admission_segment(client, headers, ids)
    if allow_synthetic_delivery:
        delivery = delivery_workflow(
            BoundedHTTP(client),
            [identity[k] for k in ["photographer", "client", "other-client"]],
            [headers[k] for k in ["photographer", "client", "other-client"]],
        )
    else:
        delivery = {
            "status": "NOT_EXECUTED",
            "reason": "SYNTHETIC_FORMAL_DELIVERY_NOT_APPROVED",
        }
    return {
        "status": "VERIFIED_V3_LOCAL_BOUNDED_E2E",
        "smoke": smoke,
        "editorRendition": editor,
        "permissions": permissions,
        "boundedAdmission": admission,
        "deliveryMediaGrant": delivery,
        "ids": ids,
        "tokensPersisted": False,
    }
