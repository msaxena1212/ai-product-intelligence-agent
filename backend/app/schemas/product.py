from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class ProductCreate(BaseModel):
    name: str = Field(
        ...,
        min_length=1,
        max_length=255,
    )

    slug: str = Field(
        ...,
        min_length=1,
        max_length=255,
    )

    url: str | None = None

    description: str | None = None

    category: str | None = None

    target_users: list[str] | None = None

    value_proposition: str | None = None

    business_model: str | None = None


class ProductResponse(BaseModel):
    model_config = ConfigDict(
        from_attributes=True
    )

    id: UUID

    name: str

    slug: str

    url: str | None

    description: str | None

    category: str | None

    target_users: list[str] | None

    value_proposition: str | None

    business_model: str | None

    created_at: datetime

    updated_at: datetime