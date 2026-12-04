# OGS

Okwii's Grocery Store: a FastAPI + SQLite backend with a static storefront.

## Running the API

```bash
cd backend
pip install -r requirements.txt
export OGS_SECRET_KEY="a-long-random-string"   # Windows: set OGS_SECRET_KEY=...
uvicorn app.main:app --reload --port 8001
```

`OGS_SECRET_KEY` is required: `app/security.py` refuses to import without it.

## Tests

```bash
cd backend
pip install -r requirements-dev.txt
pytest
```

Every test runs against a throw-away SQLite file in a temporary directory, so
`backend/ogs.db` is never touched.

| File | Covers |
|---|---|
| `tests/test_schemas.py` | product, order and customer validation, incl. Nigerian phone numbers |
| `tests/test_security.py` | password hashing, JWT creation, expiry and tampering |
| `tests/test_products_api.py` | product CRUD, search, category and price filters |
| `tests/test_auth_api.py` | registration, login, duplicate emails, token protection |
| `tests/test_orders_api.py` | pricing from the database, stock handling, rollback, order history isolation |
