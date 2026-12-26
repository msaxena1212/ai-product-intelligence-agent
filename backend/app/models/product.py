import uuid
from datetime import datetime

from sqlalchemy import JSON, ForeignKey, String, Text, Uuid, func
from sqlalchemy.dialects.mysql import MEDIUMTEXT
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.analytics.events import DEFAULT_EVENTS, EventNames
from app.database.base import Base
from app.database.types import UTCDateTime


class Product(Base):
    __tablename__ = "products"

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid,
        primary_key=True,
        default=uuid.uuid4,
    )

    name: Mapped[str] = mapped_column(
        String(255),
        nullable=False,
    )

    slug: Mapped[str] = mapped_column(
        String(255),
        unique=True,
        nullable=False,
        index=True,
    )

    url: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )

    description: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )

    category: Mapped[str | None] = mapped_column(
        String(100),
        nullable=True,
    )

    target_users: Mapped[list[str] | None] = mapped_column(
        JSON,
        nullable=True,
    )

    value_proposition: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )

    business_model: Mapped[str | None] = mapped_column(
        String(100),
        nullable=True,
    )

    # Which of the product's own events mean signup, activation and feature use.
    signup_event: Mapped[str] = mapped_column(
        String(255),
        server_default=DEFAULT_EVENTS.signup,
        nullable=False,
    )

    activation_event: Mapped[str] = mapped_column(
        String(255),
        server_default=DEFAULT_EVENTS.activation,
        nullable=False,
    )

    usage_event: Mapped[str] = mapped_column(
        String(255),
        server_default=DEFAULT_EVENTS.usage,
        nullable=False,
    )

    created_at: Mapped[datetime] = mapped_column(
        UTCDateTime,
        server_default=func.now(6),
        nullable=False,
    )

    updated_at: Mapped[datetime] = mapped_column(
        UTCDateTime,
        server_default=func.now(6),
        onupdate=func.now(6),
        nullable=False,
    )

    @property
    def event_names(self) -> EventNames:
        return EventNames(self.signup_event, self.activation_event, self.usage_event)

    sources: Mapped[list["ProductSource"]] = relationship(
        back_populates="product",
        cascade="all, delete-orphan",
    )

    features: Mapped[list["ProductFeature"]] = relationship(
        back_populates="product",
        cascade="all, delete-orphan",
    )


class ProductSource(Base):
    __tablename__ = "product_sources"

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid,
        primary_key=True,
        default=uuid.uuid4,
    )

    product_id: Mapped[uuid.UUID] = mapped_column(
        Uuid,
        ForeignKey(
            "products.id",
            ondelete="CASCADE",
        ),
        nullable=False,
        index=True,
    )

    source_type: Mapped[str] = mapped_column(
        String(50),
        nullable=False,
    )

    source_url: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )

    title: Mapped[str | None] = mapped_column(
        String(500),
        nullable=True,
    )

    # MariaDB TEXT stops at 64 KB, too small for scraped pages.
    content: Mapped[str | None] = mapped_column(
        Text().with_variant(MEDIUMTEXT, "mysql"),
        nullable=True,
    )

    # "metadata" is reserved by SQLAlchemy Declarative,
    # so the Python attribute is source_metadata while
    # the database column remains named "metadata".
    source_metadata: Mapped[dict | None] = mapped_column(
        "metadata",
        JSON,
        nullable=True,
    )

    created_at: Mapped[datetime] = mapped_column(
        UTCDateTime,
        server_default=func.now(6),
        nullable=False,
    )

    product: Mapped["Product"] = relationship(
        back_populates="sources",
    )

    features: Mapped[list["ProductFeature"]] = relationship(
        back_populates="source",
    )


class ProductFeature(Base):
    __tablename__ = "product_features"

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid,
        primary_key=True,
        default=uuid.uuid4,
    )

    product_id: Mapped[uuid.UUID] = mapped_column(
        Uuid,
        ForeignKey(
            "products.id",
            ondelete="CASCADE",
        ),
        nullable=False,
        index=True,
    )

    source_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid,
        ForeignKey(
            "product_sources.id",
            ondelete="SET NULL",
        ),
        nullable=True,
    )

    name: Mapped[str] = mapped_column(
        String(255),
        nullable=False,
    )

    description: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )

    category: Mapped[str | None] = mapped_column(
        String(100),
        nullable=True,
    )

    created_at: Mapped[datetime] = mapped_column(
        UTCDateTime,
        server_default=func.now(6),
        nullable=False,
    )

    product: Mapped["Product"] = relationship(
        back_populates="features",
    )

    source: Mapped["ProductSource | None"] = relationship(
        back_populates="features",
    )