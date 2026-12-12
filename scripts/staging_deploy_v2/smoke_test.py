"""Bounded transport with expected/actual timing records and no credential logging."""

import re
import time
from urllib.parse import parse_qs, urlsplit

from .common import Refused


class BoundedHTTP:
    def __init__(self, client, limit=40):
        if type(limit) is not int or not 1 <= limit <= 40:
            raise Refused("HTTP_REQUEST_BUDGET_REQUIRED")
        self.client, self.limit, self.records = client, limit, []
        self.started = time.monotonic()

    def call(self, method, path, expected=200, **kwargs):
        if len(self.records) >= self.limit or time.monotonic() - self.started > 120:
            raise Refused("HTTP_BUDGET_EXHAUSTED")
        parsed = urlsplit(path)
        if (
            not path.startswith("/")
            or path.startswith("//")
            or parsed.scheme
            or parsed.netloc
        ):
            raise Refused("RELATIVE_PATH_REQUIRED")
        query = parse_qs(parsed.query, keep_blank_values=True)
        if any(
            values != ["invalid.synthetic"]
            for key, values in query.items()
            if re.search(r"(?i)(token|grant|secret|code)", key)
        ):
            raise Refused("URL_CREDENTIAL_REFUSED")
        begin = time.monotonic()
        response = self.client.request(method, path, follow_redirects=False, **kwargs)
        self.records.append(
            {
                "atMonotonicSeconds": round(begin - self.started, 3),
                "method": method,
                "pathTemplate": re.sub(r"/[0-9]+(?=/|$)", "/{id}", parsed.path),
                "route": parsed.path,
                "expectedStatus": expected,
                "status": response.status_code,
                "redirect": response.is_redirect,
                "elapsedMs": round((time.monotonic() - begin) * 1000, 3),
                "bytes": len(response.content),
            }
        )
        if response.is_redirect or response.status_code != expected:
            raise Refused("HTTP_FAILURE_STOP_NO_RETRY")
        if len(response.content) > 65536:
            raise Refused("SMALL_SYNTHETIC_RESPONSE_REQUIRED")
        return response
