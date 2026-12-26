from datetime import datetime
from uuid import UUID

from typing import Annotated

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    StringConstraints,
    model_validator,
)

EventName = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=255)
]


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


class EventNamesUpdate(BaseModel):
    signup_event: EventName

    activation_event: EventName

    usage_event: EventName

    @model_validator(mode="after")
    def names_must_differ(self):
        if len({self.signup_event, self.activation_event, self.usage_event}) < 3:
            raise ValueError("Choose a different event for each step.")
        return self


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

    signup_event: str

    activation_event: str

    usage_event: str

    created_at: datetime

    updated_at: datetime