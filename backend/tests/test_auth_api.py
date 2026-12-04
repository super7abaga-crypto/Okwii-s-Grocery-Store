"""Registration, login and bearer-token protection."""

from __future__ import annotations

import pytest

from app.database import get_connection
from tests.conftest import TEST_PASSWORD


def test_register_creates_an_account(client):
    response = client.post(
        "/register",
        json={
            "full_name": "Ada Obi",
            "email": "ada@example.com",
            "password": TEST_PASSWORD,
        },
    )

    assert response.status_code == 200
    assert response.json() == {"message": "Account created successfully!"}


def test_register_lowercases_the_email_before_storing_it(client):
    client.post(
        "/register",
        json={
            "full_name": "Ada Obi",
            "email": "Ada.Obi@Example.COM",
            "password": TEST_PASSWORD,
        },
    )

    connection = get_connection()
    row = connection.execute("SELECT email FROM customers").fetchone()
    connection.close()

    assert row["email"] == "ada.obi@example.com"


def test_register_stores_a_hash_instead_of_the_plain_password(client):
    client.post(
        "/register",
        json={
            "full_name": "Ada Obi",
            "email": "ada@example.com",
            "password": TEST_PASSWORD,
        },
    )

    connection = get_connection()
    stored = connection.execute("SELECT password FROM customers").fetchone()["password"]
    connection.close()

    assert stored != TEST_PASSWORD
    assert TEST_PASSWORD not in stored


def test_register_rejects_a_duplicate_email(client, register_customer):
    register_customer(email="ada@example.com")

    response = client.post(
        "/register",
        json={
            "full_name": "Ada Again",
            "email": "ada@example.com",
            "password": TEST_PASSWORD,
        },
    )

    assert response.status_code == 409
    assert response.json()["detail"] == "An account with this email already exists."


def test_register_treats_email_duplicates_case_insensitively(client, register_customer):
    register_customer(email="ada@example.com")

    response = client.post(
        "/register",
        json={
            "full_name": "Ada Again",
            "email": "ADA@Example.com",
            "password": TEST_PASSWORD,
        },
    )

    assert response.status_code == 409


def test_register_rejects_a_short_password(client):
    response = client.post(
        "/register",
        json={"full_name": "Ada Obi", "email": "ada@example.com", "password": "short"},
    )

    assert response.status_code == 422


def test_login_returns_a_token_and_the_customer(client, register_customer):
    credentials = register_customer(email="ada@example.com")

    response = client.post("/login", json=credentials)

    assert response.status_code == 200
    body = response.json()
    assert body["message"] == "Login successful!"
    assert body["token_type"] == "bearer"
    assert body["access_token"]
    assert body["customer"]["email"] == "ada@example.com"
    assert body["customer"]["full_name"] == "Ada Obi"
    assert "password" not in body["customer"]


def test_login_accepts_a_differently_cased_email(client, register_customer):
    register_customer(email="ada@example.com")

    response = client.post(
        "/login", json={"email": "ADA@example.com", "password": TEST_PASSWORD}
    )

    assert response.status_code == 200


def test_login_with_the_wrong_password_returns_401(client, register_customer):
    credentials = register_customer(email="ada@example.com")

    response = client.post(
        "/login",
        json={"email": credentials["email"], "password": "wrongpassword"},
    )

    assert response.status_code == 401
    assert response.json()["detail"] == "Invalid email or password."


def test_login_with_an_unknown_email_returns_401(client):
    response = client.post(
        "/login", json={"email": "nobody@example.com", "password": TEST_PASSWORD}
    )

    assert response.status_code == 401
    assert response.json()["detail"] == "Invalid email or password."


def test_login_does_not_reveal_whether_the_email_exists(client, register_customer):
    register_customer(email="ada@example.com")

    wrong_password = client.post(
        "/login", json={"email": "ada@example.com", "password": "wrongpassword"}
    )
    unknown_email = client.post(
        "/login", json={"email": "nobody@example.com", "password": TEST_PASSWORD}
    )

    assert wrong_password.status_code == unknown_email.status_code == 401
    assert wrong_password.json() == unknown_email.json()


# --------------------------------------------------------------------------- #
# Protected endpoints
# --------------------------------------------------------------------------- #


def test_protected_endpoint_rejects_a_missing_token(client):
    response = client.get("/orders/my")

    assert response.status_code in (401, 403)


@pytest.mark.parametrize(
    "header",
    [
        "Bearer not-a-real-token",
        "Bearer ",
        "Basic abc123",
    ],
)
def test_protected_endpoint_rejects_a_bad_token(client, header):
    response = client.get("/orders/my", headers={"Authorization": header})

    assert response.status_code in (401, 403)


def test_protected_endpoint_accepts_a_valid_token(client, auth_headers):
    headers = auth_headers()

    response = client.get("/orders/my", headers=headers)

    assert response.status_code == 200
    assert response.json() == []


def test_token_for_a_deleted_account_is_rejected(client, auth_headers):
    headers = auth_headers()

    connection = get_connection()
    connection.execute("DELETE FROM customers")
    connection.commit()
    connection.close()

    response = client.get("/orders/my", headers=headers)

    assert response.status_code == 401
    assert response.json()["detail"] == "Customer account not found."
