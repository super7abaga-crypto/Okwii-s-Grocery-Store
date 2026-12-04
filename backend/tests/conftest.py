"""Shared fixtures for the Okwii's Grocery Store test suite.

Every test runs against a throw-away SQLite file so nothing touches the real
``backend/ogs.db``. The ``OGS_SECRET_KEY`` environment variable is set before
``app.security`` is imported, because that module refuses to load without it.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

# Must be set before app.security is imported anywhere.
os.environ.setdefault("OGS_SECRET_KEY", "test-only-secret-key-do-not-deploy")

TEST_PASSWORD = "supersecret123"
DEFAULT_PHONE = "08012345678"
DEFAULT_ADDRESS = "12 Otukpo Road, Benue State"


@pytest.fixture()
def database_path(tmp_path, monkeypatch):
    """Point the app at a temporary database file."""
    from app import database

    path = tmp_path / "ogs-test.db"
    monkeypatch.setattr(database, "DATABASE_PATH", path)
    return path


@pytest.fixture()
def schema(database_path):
    """Create every table the way the app's startup hook does."""
    from app import models

    models.create_products_table()
    models.create_customers_table()
    models.create_orders_table()
    models.create_order_items_table()
    models.add_order_phone_column()

    return database_path


@pytest.fixture()
def app_module(schema):
    """Import the FastAPI module once the temporary database is in place."""
    from app.main import app

    return app


@pytest.fixture()
def client(app_module):
    from fastapi.testclient import TestClient

    with TestClient(app_module) as test_client:
        yield test_client


@pytest.fixture()
def make_product(client):
    """Create a product through the public API and return its JSON."""

    def _make_product(**overrides):
        payload = {
            "name": "Rice",
            "description": "50kg bag of long grain rice",
            "category": "Grains",
            "price": 25.0,
            "stock": 10,
            "image": "rice.jpg",
        }
        payload.update(overrides)

        response = client.post("/products", json=payload)
        assert response.status_code == 200, response.text
        return response.json()

    return _make_product


@pytest.fixture()
def register_customer(client):
    """Register an account and return the credentials that were used."""

    def _register(email="ada@example.com", password=TEST_PASSWORD, full_name="Ada Obi"):
        response = client.post(
            "/register",
            json={"full_name": full_name, "email": email, "password": password},
        )
        assert response.status_code == 200, response.text
        return {"email": email, "password": password, "full_name": full_name}

    return _register


@pytest.fixture()
def auth_headers(client, register_customer):
    """Register a customer, log in, and return ready-to-use bearer headers."""

    def _auth_headers(email="ada@example.com", password=TEST_PASSWORD, full_name="Ada Obi"):
        credentials = register_customer(
            email=email, password=password, full_name=full_name
        )
        response = client.post(
            "/login",
            json={"email": credentials["email"], "password": credentials["password"]},
        )
        assert response.status_code == 200, response.text

        token = response.json()["access_token"]
        return {"Authorization": f"Bearer {token}"}

    return _auth_headers


def order_payload(**overrides):
    payload = {
        "items": [{"product_id": 1, "quantity": 2}],
        "phone_number": DEFAULT_PHONE,
        "delivery_address": DEFAULT_ADDRESS,
    }
    payload.update(overrides)
    return payload
