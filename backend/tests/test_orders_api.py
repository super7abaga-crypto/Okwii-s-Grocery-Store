"""Order placement: pricing, stock handling, rollback and history isolation."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from app.database import get_connection
from tests.conftest import DEFAULT_ADDRESS, DEFAULT_PHONE, order_payload


def _stock_of(product_id):
    connection = get_connection()
    row = connection.execute(
        "SELECT stock FROM products WHERE id = ?", (product_id,)
    ).fetchone()
    connection.close()
    return row["stock"]


def _count(table):
    connection = get_connection()
    total = connection.execute(f"SELECT COUNT(*) AS n FROM {table}").fetchone()["n"]
    connection.close()
    return total


# --------------------------------------------------------------------------- #
# Placing an order
# --------------------------------------------------------------------------- #


def test_create_order_returns_the_priced_order(client, make_product, auth_headers):
    product = make_product(name="Rice", price=25.0, stock=10)
    headers = auth_headers()

    response = client.post(
        "/orders",
        json=order_payload(items=[{"product_id": product["id"], "quantity": 2}]),
        headers=headers,
    )

    assert response.status_code == 200, response.text
    body = response.json()
    assert body["total"] == 50.0
    assert body["status"] == "pending"
    assert body["payment_method"] == "cash"
    assert body["payment_status"] == "pending"
    assert body["phone_number"] == DEFAULT_PHONE
    assert body["delivery_address"] == DEFAULT_ADDRESS
    assert body["items"] == [
        {
            "product_id": product["id"],
            "product_name": "Rice",
            "quantity": 2,
            "unit_price": 25.0,
            "subtotal": 50.0,
        }
    ]


def test_create_order_reduces_the_stock(client, make_product, auth_headers):
    product = make_product(stock=10)

    client.post(
        "/orders",
        json=order_payload(items=[{"product_id": product["id"], "quantity": 3}]),
        headers=auth_headers(),
    )

    assert _stock_of(product["id"]) == 7


def test_create_order_allows_buying_the_entire_stock(client, make_product, auth_headers):
    product = make_product(stock=4)

    response = client.post(
        "/orders",
        json=order_payload(items=[{"product_id": product["id"], "quantity": 4}]),
        headers=auth_headers(),
    )

    assert response.status_code == 200
    assert _stock_of(product["id"]) == 0


def test_order_totals_span_multiple_products(client, make_product, auth_headers):
    rice = make_product(name="Rice", price=25.0, stock=10)
    beans = make_product(name="Beans", price=7.5, stock=10)

    response = client.post(
        "/orders",
        json=order_payload(
            items=[
                {"product_id": rice["id"], "quantity": 2},
                {"product_id": beans["id"], "quantity": 4},
            ]
        ),
        headers=auth_headers(),
    )

    assert response.status_code == 200
    body = response.json()
    assert body["total"] == pytest.approx(80.0)
    assert len(body["items"]) == 2


def test_repeated_product_ids_are_merged_into_one_line(
    client, make_product, auth_headers
):
    product = make_product(name="Rice", price=25.0, stock=10)

    response = client.post(
        "/orders",
        json=order_payload(
            items=[
                {"product_id": product["id"], "quantity": 1},
                {"product_id": product["id"], "quantity": 2},
            ]
        ),
        headers=auth_headers(),
    )

    assert response.status_code == 200
    body = response.json()
    assert len(body["items"]) == 1
    assert body["items"][0]["quantity"] == 3
    assert body["total"] == 75.0
    assert _stock_of(product["id"]) == 7


def test_price_comes_from_the_database_not_the_request(
    client, make_product, auth_headers
):
    product = make_product(name="Rice", price=25.0, stock=10)

    # A client cannot send a price, so changing it server-side must be honoured.
    client.patch(f"/products/{product['id']}", json={"price": 100.0})

    response = client.post(
        "/orders",
        json=order_payload(items=[{"product_id": product["id"], "quantity": 1}]),
        headers=auth_headers(),
    )

    assert response.json()["total"] == 100.0


def test_order_normalises_the_phone_number(client, make_product, auth_headers):
    product = make_product()

    response = client.post(
        "/orders",
        json=order_payload(
            items=[{"product_id": product["id"], "quantity": 1}],
            phone_number="0801 234 5678",
        ),
        headers=auth_headers(),
    )

    assert response.json()["phone_number"] == "08012345678"


def test_order_records_the_order_and_its_items(client, make_product, auth_headers):
    product = make_product()

    client.post(
        "/orders",
        json=order_payload(items=[{"product_id": product["id"], "quantity": 2}]),
        headers=auth_headers(),
    )

    assert _count("orders") == 1
    assert _count("order_items") == 1


def test_order_requires_authentication(client, make_product):
    product = make_product()

    response = client.post(
        "/orders",
        json=order_payload(items=[{"product_id": product["id"], "quantity": 1}]),
    )

    assert response.status_code in (401, 403)
    assert _count("orders") == 0


def test_order_rejects_an_empty_item_list(client, auth_headers):
    response = client.post(
        "/orders", json=order_payload(items=[]), headers=auth_headers()
    )

    assert response.status_code == 422


def test_order_rejects_an_invalid_phone_number(client, make_product, auth_headers):
    product = make_product()

    response = client.post(
        "/orders",
        json=order_payload(
            items=[{"product_id": product["id"], "quantity": 1}],
            phone_number="12345",
        ),
        headers=auth_headers(),
    )

    assert response.status_code == 422


# --------------------------------------------------------------------------- #
# Failure paths
# --------------------------------------------------------------------------- #


def test_order_for_an_unknown_product_returns_404(client, auth_headers):
    response = client.post(
        "/orders",
        json=order_payload(items=[{"product_id": 999, "quantity": 1}]),
        headers=auth_headers(),
    )

    assert response.status_code == 404
    assert response.json()["detail"] == "Product 999 was not found."


def test_order_beyond_available_stock_returns_400(
    client, make_product, auth_headers
):
    product = make_product(name="Rice", stock=2)

    response = client.post(
        "/orders",
        json=order_payload(items=[{"product_id": product["id"], "quantity": 3}]),
        headers=auth_headers(),
    )

    assert response.status_code == 400
    assert response.json()["detail"] == "Not enough stock for Rice."


def test_failed_stock_check_leaves_stock_and_orders_untouched(
    client, make_product, auth_headers
):
    product = make_product(stock=2)

    client.post(
        "/orders",
        json=order_payload(items=[{"product_id": product["id"], "quantity": 99}]),
        headers=auth_headers(),
    )

    assert _stock_of(product["id"]) == 2
    assert _count("orders") == 0
    assert _count("order_items") == 0


def test_merged_quantities_are_checked_against_stock(
    client, make_product, auth_headers
):
    product = make_product(name="Rice", stock=3)

    response = client.post(
        "/orders",
        json=order_payload(
            items=[
                {"product_id": product["id"], "quantity": 2},
                {"product_id": product["id"], "quantity": 2},
            ]
        ),
        headers=auth_headers(),
    )

    assert response.status_code == 400
    assert _stock_of(product["id"]) == 3


def test_one_bad_product_cancels_the_whole_order(
    client, make_product, auth_headers
):
    good = make_product(name="Rice", stock=10)

    response = client.post(
        "/orders",
        json=order_payload(
            items=[
                {"product_id": good["id"], "quantity": 1},
                {"product_id": 4242, "quantity": 1},
            ]
        ),
        headers=auth_headers(),
    )

    assert response.status_code == 404
    assert _stock_of(good["id"]) == 10
    assert _count("orders") == 0


def test_a_database_failure_rolls_the_whole_order_back(
    client, make_product, auth_headers, app_module
):
    """If writing the items fails, the order row and stock must not survive."""
    product = make_product(stock=10)
    headers = auth_headers()

    failing_client = TestClient(app_module, raise_server_exceptions=False)
    with failing_client:
        # Drop the child table *after* startup has recreated the schema, so the
        # order header inserts but the item inserts blow up mid-transaction.
        connection = get_connection()
        connection.execute("DROP TABLE order_items")
        connection.commit()
        connection.close()

        response = failing_client.post(
            "/orders",
            json=order_payload(items=[{"product_id": product["id"], "quantity": 2}]),
            headers=headers,
        )

    assert response.status_code == 500
    assert _count("orders") == 0
    assert _stock_of(product["id"]) == 10


# --------------------------------------------------------------------------- #
# Order history
# --------------------------------------------------------------------------- #


def test_my_orders_lists_the_callers_orders(client, make_product, auth_headers):
    product = make_product()
    headers = auth_headers()

    client.post(
        "/orders",
        json=order_payload(items=[{"product_id": product["id"], "quantity": 1}]),
        headers=headers,
    )

    response = client.get("/orders/my", headers=headers)

    assert response.status_code == 200
    orders = response.json()
    assert len(orders) == 1
    assert orders[0]["items"][0]["product_name"] == "Rice"


def test_my_orders_includes_the_item_subtotal(client, make_product, auth_headers):
    product = make_product(price=12.5)
    headers = auth_headers()

    client.post(
        "/orders",
        json=order_payload(items=[{"product_id": product["id"], "quantity": 4}]),
        headers=headers,
    )

    order = client.get("/orders/my", headers=headers).json()[0]

    assert order["items"][0]["subtotal"] == pytest.approx(50.0)
    assert order["total"] == pytest.approx(50.0)


def test_my_orders_never_shows_another_customers_orders(
    client, make_product, auth_headers
):
    product = make_product(stock=20)
    ada = auth_headers(email="ada@example.com")
    ben = auth_headers(email="ben@example.com")

    client.post(
        "/orders",
        json=order_payload(items=[{"product_id": product["id"], "quantity": 1}]),
        headers=ada,
    )

    assert len(client.get("/orders/my", headers=ada).json()) == 1
    assert client.get("/orders/my", headers=ben).json() == []


def test_my_orders_returns_newest_first(client, make_product, auth_headers):
    product = make_product(stock=20)
    headers = auth_headers()

    placed = []
    for quantity in (1, 2, 3):
        response = client.post(
            "/orders",
            json=order_payload(
                items=[{"product_id": product["id"], "quantity": quantity}]
            ),
            headers=headers,
        )
        placed.append(response.json()["id"])

    # `created_at` is CURRENT_TIMESTAMP, which only has second granularity, so
    # backdate the first order explicitly to make the ordering assertion real.
    connection = get_connection()
    connection.execute(
        "UPDATE orders SET created_at = '2000-01-01 00:00:00' WHERE id = ?",
        (placed[0],),
    )
    connection.commit()
    connection.close()

    orders = client.get("/orders/my", headers=headers).json()

    assert [order["id"] for order in orders][-1] == placed[0]
    assert set(placed) == {order["id"] for order in orders}


def test_my_orders_survives_an_order_whose_product_was_deleted(
    client, make_product, auth_headers
):
    """Documents current behaviour: the JOIN drops lines for deleted products."""
    product = make_product(stock=5)
    headers = auth_headers()

    client.post(
        "/orders",
        json=order_payload(items=[{"product_id": product["id"], "quantity": 1}]),
        headers=headers,
    )
    client.delete(f"/products/{product['id']}")

    orders = client.get("/orders/my", headers=headers).json()

    assert len(orders) == 1
    assert orders[0]["items"] == []
