"""Tests for CSV ingestion validation and API ingestion endpoint.

Tests use the FastAPI TestClient only and do NOT write to the configured database.
The existing product (product-intelligence-demo) is read-only in these tests;
no destructive operations are performed.
"""

import io
import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.ingestion.csv_processor import (
    CSVValidationError,
    parse_csv,
)

client = TestClient(app)

DEMO_PRODUCT_SLUG = "product-intelligence-demo"


def _make_csv_bytes(rows: list[dict], columns: list[str] = None) -> bytes:
    """Build a CSV byte string from a list of row dicts."""
    if columns is None:
        columns = ["event_id", "user_id", "event_name", "event_timestamp", "platform", "feature", "metadata"]
    lines = [",".join(columns)]
    for row in rows:
        lines.append(",".join(str(row.get(c, "")) for c in columns))
    return "\n".join(lines).encode("utf-8")


VALID_ROW = {
    "event_id": "test-001",
    "user_id": "user-A",
    "event_name": "signup_completed",
    "event_timestamp": "2026-09-01T09:00:00Z",
    "platform": "web",
    "feature": "onboarding",
    "metadata": "",
}


class TestCSVParserValidation:
    def test_empty_bytes_raise_error(self):
        with pytest.raises(CSVValidationError, match="empty or has no header"):
            parse_csv(b"")

    def test_missing_required_columns_raise_error(self):
        csv_bytes = b"user_id,event_name\nu1,click"
        with pytest.raises(CSVValidationError, match="Missing required columns"):
            parse_csv(csv_bytes)

    def test_duplicate_columns_raise_error(self):
        csv_bytes = b"user_id,event_name,event_timestamp,user_id\nu1,click,2026-01-01T10:00:00Z,u1"
        with pytest.raises(CSVValidationError, match="duplicate column names"):
            parse_csv(csv_bytes)

    def test_unsupported_extra_columns_raise_error(self):
        csv_bytes = b"user_id,event_name,event_timestamp,extra_col\nu1,click,2026-01-01T10:00:00Z,val"
        with pytest.raises(CSVValidationError, match="Unsupported columns"):
            parse_csv(csv_bytes)

    def test_valid_rows_are_accepted(self):
        csv_bytes = _make_csv_bytes([VALID_ROW])
        accepted, rejected = parse_csv(csv_bytes)
        assert len(accepted) == 1
        assert len(rejected) == 0
        assert accepted[0]["user_id"] == "user-A"
        assert accepted[0]["event_name"] == "signup_completed"

    def test_missing_user_id_is_rejected(self):
        row = {**VALID_ROW, "user_id": "", "event_id": "test-002"}
        csv_bytes = _make_csv_bytes([row])
        accepted, rejected = parse_csv(csv_bytes)
        assert len(accepted) == 0
        assert len(rejected) == 1
        assert "user_id" in rejected[0]["error"].lower()

    def test_missing_event_name_is_rejected(self):
        row = {**VALID_ROW, "event_name": "", "event_id": "test-003"}
        csv_bytes = _make_csv_bytes([row])
        accepted, rejected = parse_csv(csv_bytes)
        assert len(accepted) == 0
        assert len(rejected) == 1

    def test_timestamp_without_timezone_is_rejected(self):
        row = {**VALID_ROW, "event_timestamp": "2026-01-01T10:00:00", "event_id": "test-004"}
        csv_bytes = _make_csv_bytes([row])
        accepted, rejected = parse_csv(csv_bytes)
        assert len(accepted) == 0
        assert len(rejected) == 1

    def test_malformed_timestamp_is_rejected(self):
        row = {**VALID_ROW, "event_timestamp": "not-a-date", "event_id": "test-005"}
        csv_bytes = _make_csv_bytes([row])
        accepted, rejected = parse_csv(csv_bytes)
        assert len(accepted) == 0
        assert len(rejected) == 1

    def test_invalid_metadata_json_is_rejected(self):
        row = {**VALID_ROW, "metadata": "{bad json", "event_id": "test-006"}
        csv_bytes = _make_csv_bytes([row])
        accepted, rejected = parse_csv(csv_bytes)
        assert len(accepted) == 0
        assert len(rejected) == 1

    def test_valid_metadata_json_is_accepted(self):
        row = {**VALID_ROW, "metadata": '{"source":"organic"}', "event_id": "test-007"}
        csv_bytes = _make_csv_bytes([row])
        accepted, rejected = parse_csv(csv_bytes)
        assert len(accepted) == 1
        assert accepted[0]["event_metadata"] == {"source": "organic"}

    def test_duplicate_event_ids_in_same_file_are_rejected(self):
        row1 = {**VALID_ROW, "event_id": "dup-id"}
        row2 = {**VALID_ROW, "event_id": "dup-id"}
        csv_bytes = _make_csv_bytes([row1, row2])
        accepted, rejected = parse_csv(csv_bytes)
        assert len(accepted) == 1
        assert len(rejected) == 1
        assert "Duplicate" in rejected[0]["error"]

    def test_mixed_valid_and_invalid_rows(self):
        rows = [
            {**VALID_ROW, "event_id": "mix-001"},
            {**VALID_ROW, "user_id": "", "event_id": "mix-002"},
            {**VALID_ROW, "event_id": "mix-003"},
        ]
        csv_bytes = _make_csv_bytes(rows)
        accepted, rejected = parse_csv(csv_bytes)
        assert len(accepted) == 2
        assert len(rejected) == 1


class TestIngestionAPIEndpoints:
    def test_upload_non_csv_returns_415(self):
        product = client.get(f"/api/v1/products/by-slug/{DEMO_PRODUCT_SLUG}")
        assert product.status_code == 200
        pid = product.json()["id"]
        response = client.post(
            f"/api/v1/products/{pid}/ingestion/csv",
            files={"file": ("data.txt", b"some text", "text/plain")},
        )
        assert response.status_code == 415

    def test_upload_empty_csv_returns_422(self):
        product = client.get(f"/api/v1/products/by-slug/{DEMO_PRODUCT_SLUG}")
        pid = product.json()["id"]
        response = client.post(
            f"/api/v1/products/{pid}/ingestion/csv",
            files={"file": ("empty.csv", b"", "text/csv")},
        )
        assert response.status_code == 422

    def test_upload_invalid_schema_csv_returns_422(self):
        product = client.get(f"/api/v1/products/by-slug/{DEMO_PRODUCT_SLUG}")
        pid = product.json()["id"]
        bad_csv = b"col_a,col_b\nval1,val2"
        response = client.post(
            f"/api/v1/products/{pid}/ingestion/csv",
            files={"file": ("bad_schema.csv", bad_csv, "text/csv")},
        )
        assert response.status_code == 422

    def test_upload_unknown_product_returns_404(self):
        fake_id = "00000000-0000-0000-0000-000000000000"
        csv_bytes = _make_csv_bytes([VALID_ROW])
        response = client.post(
            f"/api/v1/products/{fake_id}/ingestion/csv",
            files={"file": ("events.csv", csv_bytes, "text/csv")},
        )
        assert response.status_code == 404

    def test_get_unknown_job_returns_404(self):
        fake_id = "00000000-0000-0000-0000-000000000000"
        response = client.get(f"/api/v1/products/ingestion/jobs/{fake_id}")
        assert response.status_code == 404

    def test_analytics_overview_returns_actual_data(self):
        product = client.get(f"/api/v1/products/by-slug/{DEMO_PRODUCT_SLUG}")
        pid = product.json()["id"]
        response = client.get(f"/api/v1/products/{pid}/analytics/overview")
        assert response.status_code == 200
        data = response.json()
        assert data["total_events"] >= 5
        assert data["total_users"] >= 3
        assert data["product_id"] == pid

    def test_analytics_end_date_includes_whole_day(self):
        product = client.get(f"/api/v1/products/by-slug/{DEMO_PRODUCT_SLUG}")
        pid = product.json()["id"]
        response = client.get(
            f"/api/v1/products/{pid}/analytics/overview",
            params={"start_date": "2026-10-08", "end_date": "2026-10-08"},
        )
        assert response.status_code == 200
        # The sample file has four events on 2026-10-08.
        assert response.json()["total_events"] >= 4

    def test_analytics_jobs_list_has_existing_job(self):
        product = client.get(f"/api/v1/products/by-slug/{DEMO_PRODUCT_SLUG}")
        pid = product.json()["id"]
        response = client.get(f"/api/v1/products/{pid}/analytics/jobs")
        assert response.status_code == 200
        jobs = response.json()
        assert len(jobs) >= 1
        assert jobs[0]["status"] == "completed"
        assert jobs[0]["accepted_rows"] >= 5

    def test_analytics_activation_returns_valid_shape(self):
        product = client.get(f"/api/v1/products/by-slug/{DEMO_PRODUCT_SLUG}")
        pid = product.json()["id"]
        response = client.get(f"/api/v1/products/{pid}/analytics/activation")
        assert response.status_code == 200
        data = response.json()
        assert "total_signups" in data
        assert "activated_users" in data
        assert "activation_rate_pct" in data
        assert 0 <= data["activation_rate_pct"] <= 100

    def test_analytics_features_returns_valid_shape(self):
        product = client.get(f"/api/v1/products/by-slug/{DEMO_PRODUCT_SLUG}")
        pid = product.json()["id"]
        response = client.get(f"/api/v1/products/{pid}/analytics/features")
        assert response.status_code == 200
        data = response.json()
        assert "features" in data
        assert isinstance(data["features"], list)
        assert len(data["features"]) > 0

    def test_analytics_funnel_returns_ordered_steps(self):
        product = client.get(f"/api/v1/products/by-slug/{DEMO_PRODUCT_SLUG}")
        pid = product.json()["id"]
        response = client.get(f"/api/v1/products/{pid}/analytics/funnel")
        assert response.status_code == 200
        data = response.json()
        steps = data["steps"]
        assert len(steps) == 3
        for i, s in enumerate(steps):
            assert s["step_order"] == i + 1
        # First step should have the most users
        assert steps[0]["user_count"] >= steps[1]["user_count"]
        assert steps[1]["user_count"] >= steps[2]["user_count"]

    def test_analytics_retention_returns_cohorts(self):
        product = client.get(f"/api/v1/products/by-slug/{DEMO_PRODUCT_SLUG}")
        pid = product.json()["id"]
        response = client.get(f"/api/v1/products/{pid}/analytics/retention")
        assert response.status_code == 200
        data = response.json()
        assert "cohorts" in data
        assert "average_retention" in data
