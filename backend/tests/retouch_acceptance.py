"""Publish and read the exact retouch versions before customer confirmation."""


def publish_and_confirm(client, order_id, photographer_headers, customer_headers):
    published = client.patch(
        f"/api/v1/orders/{order_id}/status",
        json={"target_status": "WAITING_CLIENT_CONFIRM", "action": "upload_preview"},
        headers=photographer_headers,
    )
    assert published.status_code == 200, published.text
    review = client.get(
        f"/api/v1/customer/orders/{order_id}/retouch-review", headers=customer_headers
    )
    assert review.status_code == 200 and review.json()["editable"], review.text
    return client.post(
        f"/api/v1/orders/{order_id}/confirm-retouch",
        json={"expected_versions": [
            {"task_id": v["task_id"], "version_id": v["version_id"]}
            for v in review.json()["versions"]
        ]},
        headers=customer_headers,
    )
