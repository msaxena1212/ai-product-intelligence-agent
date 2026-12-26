import uuid
from datetime import datetime

from sqlalchemy import (
    JSON,
    ForeignKey,
    Index,
    Integer,
    String,
    UniqueConstraint,
    Uuid,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.database.base import Base
from app.database.types import UTCDateTime


class IngestionJob(Base):
    __tablename__ = "ingestion_jobs"

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid,
        primary_key=True,
        default=uuid.uuid4,
    )

    product_id: Mapped[uuid.UUID] = mapped_column(
        Uuid,
        ForeignKey("products.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    filename: Mapped[str] = mapped_column(
        String(255),
        nullable=False,
    )

    file_hash: Mapped[str] = mapped_column(
        String(64),
        nullable=False,
    )

    status: Mapped[str] = mapped_column(
        String(30),
        nullable=False,
        default="processing",
        index=True,
    )

    total_rows: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=0,
    )

    accepted_rows: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=0,
    )

    rejected_rows: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=0,
    )

    error_summary: Mapped[dict | None] = mapped_column(
        JSON,
        nullable=True,
    )

    created_at: Mapped[datetime] = mapped_column(
        UTCDateTime,
        server_default=func.now(6),
        nullable=False,
    )

    completed_at: Mapped[datetime | None] = mapped_column(
        UTCDateTime,
        nullable=True,
    )

    __table_args__ = (
        UniqueConstraint(
            "product_id",
            "file_hash",
            name="uq_ingestion_job_product_hash",
        ),
    )


class ProductEvent(Base):
    __tablename__ = "product_events"

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid,
        primary_key=True,
        default=uuid.uuid4,
    )

    product_id: Mapped[uuid.UUID] = mapped_column(
        Uuid,
        ForeignKey("products.id", ondelete="CASCADE"),
        nullable=False,
    )

    ingestion_job_id: Mapped[uuid.UUID] = mapped_column(
        Uuid,
        ForeignKey("ingestion_jobs.id", ondelete="CASCADE"),
        nullable=False,
    )

    source_event_id: Mapped[str | None] = mapped_column(
        String(255),
        nullable=True,
    )

    user_id: Mapped[str] = mapped_column(
        String(255),
        nullable=False,
    )

    event_name: Mapped[str] = mapped_column(
        String(255),
        nullable=False,
    )

    event_timestamp: Mapped[datetime] = mapped_column(
        UTCDateTime,
        nullable=False,
    )

    platform: Mapped[str | None] = mapped_column(
        String(100),
        nullable=True,
    )

    feature: Mapped[str | None] = mapped_column(
        String(255),
        nullable=True,
    )

    event_metadata: Mapped[dict | None] = mapped_column(
        "metadata",
        JSON,
        nullable=True,
    )

    created_at: Mapped[datetime] = mapped_column(
        UTCDateTime,
        server_default=func.now(6),
        nullable=False,
    )

    __table_args__ = (
        Index(
            "ix_product_events_product_timestamp",
            "product_id",
            "event_timestamp",
        ),
        Index(
            "ix_product_events_product_user_timestamp",
            "product_id",
            "user_id",
            "event_timestamp",
        ),
        Index(
            "ix_product_events_product_event_name",
            "product_id",
            "event_name",
        ),
        UniqueConstraint(
            "product_id",
            "source_event_id",
            name="uq_product_event_source_id",
        ),
    )