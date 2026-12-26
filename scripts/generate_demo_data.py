"""Generate realistic demo events and load them into a separate demo product.

The data is invented. It has patterns for the dashboard and insights to find:
- Android users activate far less often than web and iOS users.
- Weekends are quieter than weekdays.
- Usage fades as users get older, faster for users who never activated.
- Some users create a project and never come back.

Run from the project root:
    backend\\.venv\\Scripts\\python.exe scripts\\generate_demo_data.py
"""

import argparse
import asyncio
import csv
import io
import json
import os
import random
import sys
from datetime import date, datetime, time, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BACKEND = ROOT / "backend"
OUTPUT = ROOT / "data" / "generated" / "demo_events.csv"
SLUG = "taskflow-demo"
COLUMNS = [
    "event_id",
    "user_id",
    "event_name",
    "event_timestamp",
    "platform",
    "feature",
    "metadata",
]

PLATFORMS = {"web": 0.55, "android": 0.28, "ios": 0.17}
ACTIVATION_RATE = {"web": 0.68, "android": 0.34, "ios": 0.62}
CHANNELS = {"organic": 0.45, "referral": 0.2, "paid_search": 0.25, "social": 0.1}
FEATURES = {
    "tasks": 0.38,
    "search": 0.22,
    "comments": 0.16,
    "calendar": 0.11,
    "reports": 0.08,
    "export": 0.05,
}


def _pick(rng: random.Random, weights: dict[str, float]) -> str:
    return rng.choices(list(weights), weights=list(weights.values()))[0]


def generate(users: int, days: int, end: date, seed: int) -> list[dict]:
    """Return events sorted by time. The same arguments give the same events."""
    rng = random.Random(seed)
    start = end - timedelta(days=days - 1)
    end_ts = datetime.combine(end + timedelta(days=1), time.min, tzinfo=timezone.utc)

    # Signups grow over the period and dip at weekends.
    all_days = [start + timedelta(days=i) for i in range(days)]
    signup_weights = [
        (1 + i / days) * (0.5 if day.weekday() >= 5 else 1)
        for i, day in enumerate(all_days)
    ]

    events: list[dict] = []

    def add(user, name, when, platform, feature, metadata=None):
        if when < end_ts:
            events.append(
                {
                    "user_id": user,
                    "event_name": name,
                    "event_timestamp": when,
                    "platform": platform,
                    "feature": feature,
                    "metadata": json.dumps(metadata) if metadata else "",
                }
            )

    def random_time(day: date) -> datetime:
        seconds = int(rng.triangular(6, 23, 14) * 3600) + rng.randrange(60)
        return datetime.combine(day, time.min, tzinfo=timezone.utc) + timedelta(
            seconds=seconds
        )

    signup_days = rng.choices(all_days, weights=signup_weights, k=users)
    for number, signup_day in enumerate(sorted(signup_days), start=1):
        user = f"demo-user-{number:04d}"
        platform = _pick(rng, PLATFORMS)
        signup = random_time(signup_day)
        add(
            user, "signup_completed", signup, platform, "onboarding",
            {"source": _pick(rng, CHANNELS)},
        )

        activated = rng.random() < ACTIVATION_RATE[platform]
        first_use = signup
        if activated:
            # Most activate within the hour, some take a few days.
            minutes = rng.lognormvariate(3.2, 1.6)
            first_use = signup + timedelta(minutes=min(minutes, 6 * 24 * 60))
            add(user, "project_created", first_use, platform, "projects")
            if rng.random() < 0.18:
                continue  # created a project, then never came back
            if rng.random() < 0.82:
                add(
                    user, "feature_used",
                    first_use + timedelta(minutes=rng.uniform(1, 40)),
                    platform, _pick(rng, FEATURES),
                )

        base, floor = (0.62, 0.16) if activated else (0.16, 0.01)
        day = first_use.date() + timedelta(days=1)
        while day <= end:
            age = (day - signup_day).days
            chance = floor + (base - floor) * (0.9**age)
            if day.weekday() >= 5:
                chance *= 0.55
            if rng.random() < chance:
                visit = random_time(day)
                for _ in range(rng.randint(1, 5) if activated else 1):
                    visit += timedelta(minutes=rng.uniform(0.5, 12))
                    add(user, "feature_used", visit, platform, _pick(rng, FEATURES))
            day += timedelta(days=1)

    events.sort(key=lambda e: (e["event_timestamp"], e["user_id"]))
    for number, event in enumerate(events, start=1):
        event["event_id"] = f"demo-{number:06d}"
        event["event_timestamp"] = event["event_timestamp"].isoformat()
    return events


def to_csv(events: list[dict]) -> bytes:
    buffer = io.StringIO(newline="")
    writer = csv.DictWriter(buffer, fieldnames=COLUMNS, lineterminator="\n")
    writer.writeheader()
    writer.writerows(events)
    return buffer.getvalue().encode("utf-8")


def load(content: bytes) -> None:
    os.chdir(BACKEND)
    sys.path.insert(0, str(BACKEND))

    from fastapi import UploadFile
    from sqlalchemy import select

    from app.api.ingestion import upload_product_events
    from app.api.products import create_product
    from app.database.session import SessionLocal
    from app.models import IngestionJob, Product
    from app.schemas.product import ProductCreate

    with SessionLocal() as db:
        product = db.scalar(select(Product).where(Product.slug == SLUG))
        if product is None:
            product = create_product(
                ProductCreate(
                    name="TaskFlow (demo)",
                    slug=SLUG,
                    description="Invented task management app with generated data.",
                    category="Productivity",
                ),
                db,
            )
        elif db.scalar(
            select(IngestionJob.id).where(IngestionJob.product_id == product.id)
        ):
            print(f"'{SLUG}' already has data, so nothing was loaded.")
            print("To start again, delete that product and rerun this script.")
            return

        upload = UploadFile(io.BytesIO(content), filename=OUTPUT.name)
        job = asyncio.run(upload_product_events(product.id, upload, db))
        print(f"Loaded {job.accepted_rows:,} events into '{SLUG}'.")
        if job.rejected_rows:
            print(f"Rejected {job.rejected_rows:,} rows.")


def main() -> None:
    yesterday = datetime.now(timezone.utc).date() - timedelta(days=1)
    parser = argparse.ArgumentParser(description="Generate and load demo events.")
    parser.add_argument("--users", type=int, default=400)
    parser.add_argument("--days", type=int, default=60)
    parser.add_argument("--end-date", type=date.fromisoformat, default=yesterday)
    parser.add_argument("--seed", type=int, default=7)
    parser.add_argument(
        "--csv-only", action="store_true", help="write the file without loading it"
    )
    args = parser.parse_args()

    content = to_csv(generate(args.users, args.days, args.end_date, args.seed))
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT.write_bytes(content)
    print(f"Wrote {OUTPUT.relative_to(ROOT)}")
    if not args.csv_only:
        load(content)


if __name__ == "__main__":
    main()
