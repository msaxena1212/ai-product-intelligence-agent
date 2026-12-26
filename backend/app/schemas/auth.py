from pydantic import BaseModel, ConfigDict, Field

from app.services.auth import MAX_PASSWORD_LENGTH


class LoginRequest(BaseModel):
    email: str = Field(min_length=1, max_length=255)
    password: str = Field(min_length=1, max_length=MAX_PASSWORD_LENGTH)


class AccountResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    email: str
