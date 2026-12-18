from typing import Any

import pytest
from fastapi.testclient import TestClient

from order_pricing.bootstrap import Container

PROBLEM_JSON = "application/problem+json"


def order_body(**overrides: Any) -> dict[str, Any]:
    body: dict[str, Any] = {
        "customer_id": "c-42",
        "lines": [{"sku": "BOOK", "unit_price": "20.00", "quantity": 2}],
    }
    return body | overrides


def test_post_order_returns_201_with_location_and_priced_body(client: TestClient) -> None:
    body = order_body(discount={"kind": "percentage", "params": {"percent": "10"}})

    response = client.post("/v1/orders", json=body)

    assert response.status_code == 201
    created = response.json()
    assert created["total"] == "36.00"
    assert created["discount"] == "4.00"
    assert response.headers["Location"].endswith(f"/v1/orders/{created['id']}")


def test_get_order_returns_stored_order(client: TestClient) -> None:
    created = client.post("/v1/orders", json=order_body()).json()

    response = client.get(f"/v1/orders/{created['id']}")

    assert response.status_code == 200
    assert response.json() == created


def test_get_missing_order_returns_404_problem(client: TestClient) -> None:
    response = client.get("/v1/orders/does-not-exist", headers={"X-Request-ID": "req-1"})

    assert response.status_code == 404
    assert response.headers["content-type"] == PROBLEM_JSON
    problem = response.json()
    assert problem["type"].endswith("/order-not-found")
    assert problem["request_id"] == "req-1"
    assert problem["instance"] == "/v1/orders/does-not-exist"


@pytest.mark.parametrize(
    ("body", "bad_field"),
    [
        (order_body(lines=[]), "body.lines"),
        (
            order_body(lines=[{"sku": "A", "unit_price": "-1", "quantity": 1}]),
            "body.lines.0.unit_price",
        ),
        (
            order_body(lines=[{"sku": "A", "unit_price": "1", "quantity": 0}]),
            "body.lines.0.quantity",
        ),
        (order_body(unexpected="x"), "body.unexpected"),
    ],
)
def test_post_invalid_order_returns_422_with_field_errors(
    client: TestClient, body: dict[str, Any], bad_field: str
) -> None:
    response = client.post("/v1/orders", json=body)

    assert response.status_code == 422
    assert response.headers["content-type"] == PROBLEM_JSON
    assert bad_field in [error["field"] for error in response.json()["errors"]]


def test_post_order_with_unknown_discount_returns_422_business_problem(client: TestClient) -> None:
    response = client.post("/v1/orders", json=order_body(discount={"kind": "mystery"}))

    assert response.status_code == 422
    assert response.json()["type"].endswith("/business-rule-violation")


def test_list_orders_paginates(client: TestClient) -> None:
    for _ in range(3):
        client.post("/v1/orders", json=order_body())

    first = client.get("/v1/orders", params={"limit": 2}).json()
    second = client.get("/v1/orders", params={"limit": 2, "offset": first["next_offset"]}).json()

    assert len(first["items"]) == 2
    assert first["next_offset"] == 2
    assert len(second["items"]) == 1
    assert second["next_offset"] is None


def test_list_orders_rejects_limit_above_maximum(client: TestClient) -> None:
    response = client.get("/v1/orders", params={"limit": 1000})

    assert response.status_code == 422


def test_unknown_route_returns_problem(client: TestClient) -> None:
    response = client.get("/v1/nothing-here")

    assert response.status_code == 404
    assert response.headers["content-type"] == PROBLEM_JSON


def test_response_echoes_or_generates_request_id(client: TestClient) -> None:
    echoed = client.get("/health/live", headers={"X-Request-ID": "abc-123"})
    generated = client.get("/health/live")

    assert echoed.headers["X-Request-ID"] == "abc-123"
    assert len(generated.headers["X-Request-ID"]) == 32


def test_unexpected_error_returns_generic_500_without_internals(
    client: TestClient, container: Container, monkeypatch: pytest.MonkeyPatch
) -> None:
    def explode(**_: object) -> None:
        raise RuntimeError("database password is hunter2")

    # Test-only failure injection on the container's object, not a module patch.
    monkeypatch.setattr(container.order_queries, "page", explode)

    response = client.get("/v1/orders")

    assert response.status_code == 500
    assert "hunter2" not in response.text
    assert response.json()["request_id"] == response.headers["X-Request-ID"]


def test_health_probes_report_ok(client: TestClient) -> None:
    assert client.get("/health/live").json() == {"status": "ok"}
    assert client.get("/health/ready").json() == {"status": "ok"}


def test_openapi_documents_problem_responses(client: TestClient) -> None:
    spec = client.get("/openapi.json").json()

    assert "404" in spec["paths"]["/v1/orders/{order_id}"]["get"]["responses"]
