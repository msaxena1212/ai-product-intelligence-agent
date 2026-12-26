"""Shared fixtures.

API tests run inside a database transaction that is rolled back afterwards,
so they need a migrated database but no data, and leave nothing behind.
"""

from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.api.auth import require_account
from app.database.session import engine, get_db
from app.main import app
from app.models import Account

SAMPLE_CSV = Path(__file__).resolve().parent.parent / "sample_product_events.csv"


@pytest.fixture
def client(anonymous_client):
    """An API client that counts as signed in."""
    app.dependency_overrides[require_account] = lambda: Account(email="test@example.com")
    yield anonymous_client
    app.dependency_overrides.pop(require_account, None)


@pytest.fixture
def anonymous_client(db_session):
    yield TestClient(app)


@pytest.fixture
def db_session():
    """A session for tests; the API uses the same transaction."""
    with engine.connect() as connection:
        transaction = connection.begin()

        def get_test_db():
            # Commits inside the app only release a savepoint.
            with Session(
                bind=connection,
                autoflush=False,
                join_transaction_mode="create_savepoint",
            ) as session:
                yield session

        app.dependency_overrides[get_db] = get_test_db
        try:
            with Session(
                bind=connection, join_transaction_mode="create_savepoint"
            ) as session:
                yield session
        finally:
            app.dependency_overrides.pop(get_db, None)
            transaction.rollback()


@pytest.fixture
def product_id(client):
    """A product holding the five sample events."""
    response = client.post(
        "/api/v1/products", json={"name": "Pytest", "slug": "pytest-product"}
    )
    assert response.status_code == 201, response.text
    pid = response.json()["id"]

    response = client.post(
        f"/api/v1/products/{pid}/ingestion/csv",
        files={"file": ("sample.csv", SAMPLE_CSV.read_bytes(), "text/csv")},
    )
    assert response.status_code == 201, response.text
    return pid
