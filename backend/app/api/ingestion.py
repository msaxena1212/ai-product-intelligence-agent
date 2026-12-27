import hashlib
from datetime import datetime, timezone
from pathlib import Path
from uuid import UUID

from fastapi import (
    APIRouter,
    Depends,
    File,
    HTTPException,
    UploadFile,
    status,
)
from sqlalchemy import insert, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.auth import require_account
from app.database.session import get_db
from app.models.ingestion import IngestionJob, ProductEvent
from app.models.product import Product
from app.schemas.ingestion import (
    IngestionJobResponse,
    IngestionUploadResponse,
)
from app.ingestion.csv_processor import (
    CSVValidationError,
    MAX_ROWS,
    parse_csv,
)


router = APIRouter(
    prefix="/products",
    tags=["Analytics Ingestion"],
)

MAX_FILE_SIZE = 10 * 1024 * 1024
MAX_REPORTED_ERRORS = 100


@router.post(
    "/{product_id}/ingestion/csv",
    response_model=IngestionUploadResponse,
    status_code=status.HTTP_201_CREATED,
)
async def upload_product_events(
    product_id: UUID,
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
):
    filename = Path(file.filename or "").name

    if not filename or Path(filename).suffix.lower() != ".csv":
        raise HTTPException(
            status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            detail="Upload a .csv file.",
        )

    product = db.get(Product, product_id)

    if product is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Product not found.",
        )

    content = await file.read(MAX_FILE_SIZE + 1)
    await file.close()

    if not content:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="The uploaded file is empty.",
        )

    if len(content) > MAX_FILE_SIZE:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail="The maximum CSV upload size is 10 MB.",
        )

    file_hash = hashlib.sha256(content).hexdigest()

    existing_job = db.scalar(
        select(IngestionJob).where(
            IngestionJob.product_id == product_id,
            IngestionJob.file_hash == file_hash,
        )
    )

    if existing_job:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={
                "message": "This exact file has already been imported for this product.",
                "job_id": str(existing_job.id),
                "status": existing_job.status,
            },
        )

    try:
        accepted, rejected = parse_csv(content)
    except CSVValidationError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=str(exc),
        ) from exc

    # Avoid database uniqueness violations for event IDs that
    # were imported in an earlier file for the same product.
    source_ids = [
        row["source_event_id"]
        for row in accepted
        if row["source_event_id"]
    ]

    existing_ids: set[str] = set()

    if source_ids:
        existing_ids = set(
            db.scalars(
                select(ProductEvent.source_event_id).where(
                    ProductEvent.product_id == product_id,
                    ProductEvent.source_event_id.in_(source_ids),
                )
            ).all()
        )

    new_events = []

    for row in accepted:
        event_id = row["source_event_id"]

        if event_id and event_id in existing_ids:
            rejected.append({
                "row": None,
                "error": f"Event ID already imported: {event_id}",
            })
            continue

        new_events.append(row)

    total_rows = len(new_events) + len(rejected)

    job = IngestionJob(
        product_id=product_id,
        filename=filename[:255],
        file_hash=file_hash,
        status="processing",
        total_rows=total_rows,
        accepted_rows=0,
        rejected_rows=0,
    )

    try:
        db.add(job)
        db.flush()

        # Bulk insert: adding objects one by one makes MariaDB run a
        # separate INSERT for every row.
        if new_events:
            db.execute(
                insert(ProductEvent),
                [
                    {
                        "product_id": product_id,
                        "ingestion_job_id": job.id,
                        **row,
                    }
                    for row in new_events
                ],
            )

        job.accepted_rows = len(new_events)
        job.rejected_rows = len(rejected)
        job.status = (
            "failed"
            if not new_events
            else "completed_with_errors"
            if rejected
            else "completed"
        )
        job.error_summary = {
            "errors": rejected[:MAX_REPORTED_ERRORS],
            "errors_truncated": len(rejected) > MAX_REPORTED_ERRORS,
        }
        job.completed_at = datetime.now(timezone.utc)

        db.commit()
        db.refresh(job)

    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                "The upload conflicted with existing data. "
                "Check event IDs and retry with a corrected file."
            ),
        ) from exc

    return job


@router.get(
    "/ingestion/jobs/{job_id}",
    response_model=IngestionJobResponse,
    dependencies=[Depends(require_account)],  # file names and rejected rows
)
def get_ingestion_job(
    job_id: UUID,
    db: Session = Depends(get_db),
):
    job = db.get(IngestionJob, job_id)

    if job is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Ingestion job not found.",
        )

    return job