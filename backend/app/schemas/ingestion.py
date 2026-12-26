from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict


class IngestionJobResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    product_id: UUID
    filename: str
    status: str
    total_rows: int
    accepted_rows: int
    rejected_rows: int
    error_summary: dict | None
    created_at: datetime
    completed_at: datetime | None


class IngestionUploadResponse(IngestionJobResponse):
    pass