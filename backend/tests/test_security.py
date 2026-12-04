"""Password hashing and JWT behaviour in ``app.security``."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

import jwt
import pytest

from app import security


# --------------------------------------------------------------------------- #
# Passwords
# --------------------------------------------------------------------------- #


def test_hash_password_does_not_return_the_plain_text():
    hashed = security.hash_password("supersecret123")

    assert hashed != "supersecret123"
    assert "supersecret123" not in hashed


def test_hash_password_is_salted_so_the_same_input_hashes_differently():
    first = security.hash_password("supersecret123")
    second = security.hash_password("supersecret123")

    assert first != second


def test_verify_password_accepts_the_correct_password():
    hashed = security.hash_password("supersecret123")

    assert security.verify_password("supersecret123", hashed) is True


@pytest.mark.parametrize(
    "candidate",
    ["supersecret124", "SuperSecret123", "", "supersecret123 "],
)
def test_verify_password_rejects_wrong_passwords(candidate):
    hashed = security.hash_password("supersecret123")

    assert security.verify_password(candidate, hashed) is False


# --------------------------------------------------------------------------- #
# Access tokens
# --------------------------------------------------------------------------- #


def test_access_token_round_trips_the_customer_id():
    token = security.create_access_token(42)

    assert isinstance(token, str)
    assert security.decode_access_token(token) == 42


def test_access_token_stores_the_subject_as_a_string():
    token = security.create_access_token(7)
    payload = jwt.decode(token, security.SECRET_KEY, algorithms=[security.ALGORITHM])

    assert payload["sub"] == "7"


def test_access_token_expires_in_about_twenty_four_hours():
    token = security.create_access_token(1)
    payload = jwt.decode(token, security.SECRET_KEY, algorithms=[security.ALGORITHM])

    expires_at = datetime.fromtimestamp(payload["exp"], tz=timezone.utc)
    remaining = expires_at - datetime.now(timezone.utc)

    assert timedelta(hours=23, minutes=55) < remaining <= timedelta(hours=24, minutes=1)


def test_decode_returns_none_for_an_expired_token():
    expired = jwt.encode(
        {
            "sub": "5",
            "exp": datetime.now(timezone.utc) - timedelta(seconds=5),
        },
        security.SECRET_KEY,
        algorithm=security.ALGORITHM,
    )

    assert security.decode_access_token(expired) is None


def test_decode_returns_none_for_a_token_signed_with_another_key():
    forged = jwt.encode({"sub": "5"}, "some-other-key", algorithm=security.ALGORITHM)

    assert security.decode_access_token(forged) is None


@pytest.mark.parametrize(
    "token",
    [
        "not-a-token",
        "",
        "a.b.c",
        "eyJhbGciOiJIUzI1NiJ9.e30.",  # no signature
    ],
)
def test_decode_returns_none_for_malformed_tokens(token):
    assert security.decode_access_token(token) is None


def test_decode_returns_none_when_the_subject_is_missing():
    token = jwt.encode(
        {"exp": datetime.now(timezone.utc) + timedelta(hours=1)},
        security.SECRET_KEY,
        algorithm=security.ALGORITHM,
    )

    assert security.decode_access_token(token) is None


@pytest.mark.parametrize("subject", ["abc", "1.5", "0", "-4", ""])
def test_decode_returns_none_for_non_positive_or_non_numeric_subjects(subject):
    token = jwt.encode(
        {
            "sub": subject,
            "exp": datetime.now(timezone.utc) + timedelta(hours=1),
        },
        security.SECRET_KEY,
        algorithm=security.ALGORITHM,
    )

    assert security.decode_access_token(token) is None


def test_decode_accepts_the_smallest_valid_customer_id():
    token = security.create_access_token(1)

    assert security.decode_access_token(token) == 1
