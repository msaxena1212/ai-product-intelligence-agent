import csv
import io
import json
from datetime import datetime, timezone
from typing import Any


REQUIRED_COLUMNS = {
    "user_id",
    "event_name",
    "event_timestamp",
}

OPTIONAL_COLUMNS = {
    "event_id",
    "platform",
    "feature",
    "metadata",
}

MAX_ROWS = 100_000


class CSVValidationError(ValueError):
    pass


def parse_timestamp(value: str) -> datetime:
    value = value.strip()

    if not value:
        raise ValueError("event_timestamp is required")

    normalized = value[:-1] + "+00:00" if value.endswith("Z") else value
    parsed = datetime.fromisoformat(normalized)

    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise ValueError(
            "event_timestamp must include a timezone, "
            "for example 2026-10-10T10:30:00Z"
        )

    return parsed.astimezone(timezone.utc)


def parse_metadata(value: str) -> dict[str, Any] | None:
    if not value.strip():
        return None

    parsed = json.loads(value)

    if not isinstance(parsed, dict):
        raise ValueError("metadata must be a JSON object")

    return parsed


def parse_csv(content: bytes) -> tuple[list[dict], list[dict]]:
    try:
        text = content.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise CSVValidationError(
            "The CSV must use UTF-8 encoding."
        ) from exc

    reader = csv.DictReader(io.StringIO(text))

    if not reader.fieldnames:
        raise CSVValidationError("The CSV file is empty or has no header.")

    headers = [
        header.strip() if header else ""
        for header in reader.fieldnames
    ]

    if len(headers) != len(set(headers)):
        raise CSVValidationError(
            "The CSV contains duplicate column names."
        )

    missing = REQUIRED_COLUMNS - set(headers)

    if missing:
        raise CSVValidationError(
            f"Missing required columns: {', '.join(sorted(missing))}"
        )

    unknown = set(headers) - REQUIRED_COLUMNS - OPTIONAL_COLUMNS

    if unknown:
        raise CSVValidationError(
            "Unsupported columns: " + ", ".join(sorted(unknown))
        )

    accepted: list[dict] = []
    rejected: list[dict] = []
    seen_event_ids: set[str] = set()

    for row_number, raw_row in enumerate(reader, start=2):
        if row_number > MAX_ROWS + 1:
            raise CSVValidationError(
                f"The file exceeds the limit of {MAX_ROWS:,} data rows."
            )

        row = {
            (key.strip() if key else ""): (value or "").strip()
            for key, value in raw_row.items()
            if key is not None
        }

        try:
            user_id = row.get("user_id", "")
            event_name = row.get("event_name", "")

            if not user_id:
                raise ValueError("user_id is required")

            if len(user_id) > 255:
                raise ValueError("user_id cannot exceed 255 characters")

            if not event_name:
                raise ValueError("event_name is required")

            if len(event_name) > 255:
                raise ValueError("event_name cannot exceed 255 characters")

            event_id = row.get("event_id") or None

            if event_id and len(event_id) > 255:
                raise ValueError("event_id cannot exceed 255 characters")

            if event_id and event_id in seen_event_ids:
                raise ValueError(f"Duplicate event_id in file: {event_id}")

            timestamp = parse_timestamp(row.get("event_timestamp", ""))

            platform = row.get("platform") or None
            feature = row.get("feature") or None

            if platform and len(platform) > 100:
                raise ValueError("platform cannot exceed 100 characters")

            if feature and len(feature) > 255:
                raise ValueError("feature cannot exceed 255 characters")

            metadata = parse_metadata(row.get("metadata", ""))

            if event_id:
                seen_event_ids.add(event_id)

            accepted.append({
                "source_event_id": event_id,
                "user_id": user_id,
                "event_name": event_name,
                "event_timestamp": timestamp,
                "platform": platform,
                "feature": feature,
                "event_metadata": metadata,
            })

        except (ValueError, json.JSONDecodeError) as exc:
            rejected.append({
                "row": row_number,
                "error": str(exc),
            })

    return accepted, rejected