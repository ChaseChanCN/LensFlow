"""Serial, header-only private-media checks; client and fixtures supplied explicitly."""

import time

from .common import Refused, sha


class BoundedHTTP:
    def __init__(self, client, limit=40):
        if not 1 <= limit <= 40:
            raise Refused("REQUEST_BUDGET_INVALID")
        self.client, self.limit, self.records = client, limit, []
        self.started = time.monotonic()

    def call(self, method, path, expected=200, **kwargs):
        if len(self.records) >= self.limit or time.monotonic() - self.started > 120:
            raise Refused("HTTP_BUDGET_EXHAUSTED")
        if not path.startswith("/") or path.startswith("//") or "://" in path:
            raise Refused("RELATIVE_ROUTE_REQUIRED")
        response = self.client.request(method, path, follow_redirects=False, **kwargs)
        self.records.append(
            {
                "method": method,
                "route": path.split("?")[0],
                "status": response.status_code,
                "bytes": len(response.content),
            }
        )
        if response.is_redirect or response.status_code != expected:
            raise Refused("HTTP_EXPECTATION_FAILED")
        if len(response.content) > 1024 * 1024:
            raise Refused("RESPONSE_SIZE_BUDGET_EXCEEDED")
        return response


def verify_media(response, expected=None):
    if (
        not response.headers.get("content-type", "").startswith("image/jpeg")
        or "no-store" not in response.headers.get("cache-control", "")
        or "authorization" not in response.headers.get("vary", "").lower()
        or response.headers.get("x-content-type-options") != "nosniff"
        or int(response.headers.get("content-length", -1)) != len(response.content)
        or not response.content.startswith(b"\xff\xd8\xff")
        or (expected is not None and response.content != expected)
    ):
        raise Refused("PRIVATE_MEDIA_CONTRACT_FAILED")
    return {"bytes": len(response.content), "sha256": sha(response.content)}


def smoke(http, user_id, bearer, grant, check_readiness=True):
    # Tokens remain in memory and headers; neither request headers nor bodies are recorded.
    http.call("GET", "/health")
    if check_readiness:
        http.call("GET", "/ready")
    if http.call("GET", "/api/v1/auth/me", headers=bearer).json()["id"] != user_id:
        raise Refused("ME_IDENTITY_MISMATCH")
    http.call("GET", "/api/v1/customer/orders", headers=bearer)
    media = http.call(
        "GET",
        "/api/v1/customer/media",
        headers={"Authorization": "MediaGrant " + grant},
    )
    result = verify_media(media)
    http.call("GET", "/api/v1/customer/media", 401)
    http.call(
        "GET",
        "/api/v1/customer/media",
        401,
        headers={"Authorization": "MediaGrant invalid.synthetic"},
    )
    http.call(
        "GET",
        "/api/v1/customer/media?_wx_redirect=1",
        422,
        headers={"Authorization": "MediaGrant " + grant},
    )
    # Query keys only, deliberately never place a real credential in a URL.
    http.call("GET", "/api/v1/customer/media?token=invalid.synthetic", 422)
    return {
        "status": "PASS",
        "media": result,
        "requests": http.records,
        "readinessVerified": check_readiness,
    }
