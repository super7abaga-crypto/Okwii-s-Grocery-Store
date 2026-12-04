"""Validation rules for the request/response models in ``app.schemas``."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from app.schemas import (
    CustomerCreate,
    OrderCreate,
    OrderItemCreate,
    ProductCreate,
    ProductUpdate,
)


def _order(**overrides):
    payload = {
        "items": [{"product_id": 1, "quantity": 1}],
        "phone_number": "08012345678",
        "delivery_address": "12 Otukpo Road, Benue State",
    }
    payload.update(overrides)
    return payload


# --------------------------------------------------------------------------- #
# ProductCreate
# --------------------------------------------------------------------------- #


def test_product_create_accepts_a_complete_product():
    product = ProductCreate(
        name="Rice",
        description="50kg bag",
        category="Grains",
        price=25.5,
        stock=4,
        image="rice.jpg",
    )

    assert product.name == "Rice"
    assert product.price == 25.5
    assert product.stock == 4


def test_product_create_defaults_description_and_image_to_empty_strings():
    product = ProductCreate(name="Rice", category="Grains", price=1.0, stock=0)

    assert product.description == ""
    assert product.image == ""


@pytest.mark.parametrize("name", ["", "a"])
def test_product_create_rejects_names_shorter_than_two_characters(name):
    with pytest.raises(ValidationError):
        ProductCreate(name=name, category="Grains", price=1.0, stock=0)


@pytest.mark.parametrize("price", [0, -1, -0.01])
def test_product_create_rejects_non_positive_prices(price):
    with pytest.raises(ValidationError):
        ProductCreate(name="Rice", category="Grains", price=price, stock=1)


def test_product_create_rejects_negative_stock():
    with pytest.raises(ValidationError):
        ProductCreate(name="Rice", category="Grains", price=1.0, stock=-1)


def test_product_create_allows_zero_stock():
    product = ProductCreate(name="Rice", category="Grains", price=1.0, stock=0)

    assert product.stock == 0


# --------------------------------------------------------------------------- #
# ProductUpdate
# --------------------------------------------------------------------------- #


def test_product_update_is_fully_optional():
    update = ProductUpdate()

    assert update.model_dump(exclude_unset=True) == {}


def test_product_update_exclude_unset_keeps_only_supplied_fields():
    update = ProductUpdate(price=9.99)

    assert update.model_dump(exclude_unset=True) == {"price": 9.99}


def test_product_update_still_enforces_field_constraints():
    with pytest.raises(ValidationError):
        ProductUpdate(price=0)

    with pytest.raises(ValidationError):
        ProductUpdate(stock=-5)

    with pytest.raises(ValidationError):
        ProductUpdate(name="a")


# --------------------------------------------------------------------------- #
# OrderItemCreate / OrderCreate
# --------------------------------------------------------------------------- #


@pytest.mark.parametrize(
    "payload",
    [
        {"product_id": 0, "quantity": 1},
        {"product_id": -3, "quantity": 1},
        {"product_id": 1, "quantity": 0},
        {"product_id": 1, "quantity": -2},
    ],
)
def test_order_item_requires_positive_id_and_quantity(payload):
    with pytest.raises(ValidationError):
        OrderItemCreate(**payload)


def test_order_requires_at_least_one_item():
    with pytest.raises(ValidationError):
        OrderCreate(**_order(items=[]))


@pytest.mark.parametrize(
    "phone",
    [
        "08012345678",
        "09012345678",
        "07012345678",
        "08112345678",
        "+2348012345678",
        "2348012345678",
        "+2349012345678",
        "2347012345678",
    ],
)
def test_order_accepts_nigerian_phone_formats(phone):
    order = OrderCreate(**_order(phone_number=phone))

    assert order.phone_number.lstrip("+") in {
        "08012345678",
        "09012345678",
        "07012345678",
        "08112345678",
        "2348012345678",
        "2349012345678",
        "2347012345678",
    }


@pytest.mark.parametrize(
    "raw, expected",
    [
        ("0801 234 5678", "08012345678"),
        ("0801-234-5678", "08012345678"),
        ("(0801) 234 5678", "08012345678"),
        ("+234 801 234 5678", "+2348012345678"),
    ],
)
def test_order_strips_spaces_hyphens_and_brackets_from_phone(raw, expected):
    order = OrderCreate(**_order(phone_number=raw))

    assert order.phone_number == expected


@pytest.mark.parametrize(
    "phone",
    [
        "0801234567",       # one digit short
        "080123456789",     # one digit too many
        "06012345678",      # 06 is not a Nigerian mobile prefix
        "0801234567a",      # contains a letter
        "+12348012345678",  # wrong country code
        "12345678901",      # does not start with 0 or 234
        "0701234567890",    # too long
    ],
)
def test_order_rejects_invalid_nigerian_phone_numbers(phone):
    with pytest.raises(ValidationError):
        OrderCreate(**_order(phone_number=phone))


def test_order_rejects_phone_numbers_below_the_minimum_length():
    with pytest.raises(ValidationError):
        OrderCreate(**_order(phone_number="123456"))


def test_order_trims_whitespace_around_the_delivery_address():
    order = OrderCreate(**_order(delivery_address="   12 Otukpo Road, Benue   "))

    assert order.delivery_address == "12 Otukpo Road, Benue"


@pytest.mark.parametrize(
    "address",
    [
        "",
        "Short",
        "123456789",
        "   nine    ",
    ],
)
def test_order_rejects_incomplete_delivery_addresses(address):
    with pytest.raises(ValidationError):
        OrderCreate(**_order(delivery_address=address))


def test_order_accepts_a_ten_character_delivery_address():
    order = OrderCreate(**_order(delivery_address="1234567890"))

    assert order.delivery_address == "1234567890"


# --------------------------------------------------------------------------- #
# CustomerCreate
# --------------------------------------------------------------------------- #


def test_customer_create_requires_an_eight_character_password():
    with pytest.raises(ValidationError):
        CustomerCreate(full_name="Ada Obi", email="ada@example.com", password="short")

    customer = CustomerCreate(
        full_name="Ada Obi", email="ada@example.com", password="12345678"
    )
    assert customer.password == "12345678"


def test_customer_create_requires_a_two_character_full_name():
    with pytest.raises(ValidationError):
        CustomerCreate(full_name="A", email="ada@example.com", password="12345678")


def test_customer_create_does_not_validate_the_email_format_yet():
    """Documents current behaviour: email is a plain string, not EmailStr."""
    customer = CustomerCreate(
        full_name="Ada Obi", email="not-an-email", password="12345678"
    )

    assert customer.email == "not-an-email"
