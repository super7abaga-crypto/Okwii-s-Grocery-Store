"""Product CRUD and filtering through the HTTP API."""

from __future__ import annotations

import pytest


def test_home_endpoint_greets_the_caller(client):
    response = client.get("/")

    assert response.status_code == 200
    assert response.json() == {"message": "Welcome to Okwii's Grocery Store API"}


def test_create_product_returns_the_stored_record(client):
    response = client.post(
        "/products",
        json={
            "name": "Yam",
            "description": "Tubers of yam",
            "category": "Tubers",
            "price": 12.5,
            "stock": 30,
            "image": "yam.jpg",
        },
    )

    assert response.status_code == 200
    body = response.json()
    assert body["id"] >= 1
    assert body["name"] == "Yam"
    assert body["price"] == 12.5
    assert body["stock"] == 30


def test_create_product_persists_it_so_it_can_be_listed(client, make_product):
    created = make_product(name="Beans")

    response = client.get("/products")

    assert response.status_code == 200
    names = [product["name"] for product in response.json()]
    assert created["name"] in names


def test_create_product_rejects_invalid_payloads(client):
    response = client.post(
        "/products",
        json={"name": "a", "category": "Tubers", "price": 0, "stock": -1},
    )

    assert response.status_code == 422


def test_list_products_returns_every_product(client, make_product):
    make_product(name="Rice", category="Grains")
    make_product(name="Beans", category="Legumes")

    response = client.get("/products")

    assert response.status_code == 200
    assert len(response.json()) == 2


def test_search_matches_part_of_the_product_name(client, make_product):
    make_product(name="Long Grain Rice")
    make_product(name="Brown Beans")

    response = client.get("/products", params={"search": "rice"})

    assert response.status_code == 200
    names = [product["name"] for product in response.json()]
    assert names == ["Long Grain Rice"]


def test_search_that_matches_nothing_returns_an_empty_list(client, make_product):
    make_product(name="Rice")

    response = client.get("/products", params={"search": "plantain"})

    assert response.status_code == 200
    assert response.json() == []


def test_filter_by_category(client, make_product):
    make_product(name="Rice", category="Grains")
    make_product(name="Beans", category="Legumes")

    response = client.get("/products", params={"category": "Legumes"})

    assert [product["name"] for product in response.json()] == ["Beans"]


@pytest.mark.parametrize(
    "params, expected",
    [
        ({"min_price": 10}, {"Rice"}),
        ({"max_price": 10}, {"Beans"}),
        ({"min_price": 5, "max_price": 15}, {"Beans"}),
        ({"min_price": 100}, set()),
    ],
)
def test_price_range_filters(client, make_product, params, expected):
    make_product(name="Rice", price=20.0)
    make_product(name="Beans", price=8.0)

    response = client.get("/products", params=params)

    assert response.status_code == 200
    assert {product["name"] for product in response.json()} == expected


def test_filters_combine(client, make_product):
    make_product(name="Rice", category="Grains", price=20.0)
    make_product(name="Beans", category="Legumes", price=8.0)

    response = client.get(
        "/products", params={"search": "e", "category": "Grains", "max_price": 25}
    )

    assert [product["name"] for product in response.json()] == ["Rice"]


def test_update_product_changes_only_the_supplied_fields(client, make_product):
    created = make_product(name="Rice", price=20.0, stock=5)

    response = client.patch(f"/products/{created['id']}", json={"price": 18.5})

    assert response.status_code == 200
    body = response.json()
    assert body["price"] == 18.5
    assert body["name"] == "Rice"
    assert body["stock"] == 5


def test_update_product_can_change_several_fields_at_once(client, make_product):
    created = make_product(name="Rice", category="Grains", stock=5)

    response = client.patch(
        f"/products/{created['id']}",
        json={"name": "Ofada Rice", "category": "Local", "stock": 12},
    )

    assert response.status_code == 200
    body = response.json()
    assert body["name"] == "Ofada Rice"
    assert body["category"] == "Local"
    assert body["stock"] == 12


def test_update_is_visible_on_the_next_read(client, make_product):
    created = make_product(stock=5)
    client.patch(f"/products/{created['id']}", json={"stock": 99})

    products = client.get("/products").json()

    assert products[0]["stock"] == 99


def test_update_missing_product_returns_404(client):
    response = client.patch("/products/999", json={"price": 1.0})

    assert response.status_code == 404
    assert response.json()["detail"] == "Product not found"


def test_update_with_an_empty_body_returns_400(client, make_product):
    created = make_product()

    response = client.patch(f"/products/{created['id']}", json={})

    assert response.status_code == 400
    assert response.json()["detail"] == "No update information provided"


def test_update_with_invalid_values_returns_422(client, make_product):
    created = make_product()

    response = client.patch(f"/products/{created['id']}", json={"price": -1})

    assert response.status_code == 422


def test_delete_product_removes_it(client, make_product):
    created = make_product()

    response = client.delete(f"/products/{created['id']}")

    assert response.status_code == 200
    assert response.json() == {"message": "Product deleted successfully"}
    assert client.get("/products").json() == []


def test_delete_missing_product_returns_404(client):
    response = client.delete("/products/404")

    assert response.status_code == 404
    assert response.json()["detail"] == "Product not found"


def test_deleting_a_product_does_not_remove_its_neighbours(client, make_product):
    keep = make_product(name="Rice")
    drop = make_product(name="Beans")

    client.delete(f"/products/{drop['id']}")

    remaining = client.get("/products").json()
    assert [product["id"] for product in remaining] == [keep["id"]]
