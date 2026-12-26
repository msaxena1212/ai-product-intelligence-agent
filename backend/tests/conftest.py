"""Shared fixtures.

API tests run inside a database transaction that is rolled back afterwards,
so they need a migrated database but no data, and leave nothing behind.
"""

from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.database.session import engine, get_db
from app.main import app

SAMPLE_CSV = Path(__file__).resolve().parent.parent / "sample_product_events.csv"


@pytest.fixture
def client():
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
            yield TestClient(app)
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
