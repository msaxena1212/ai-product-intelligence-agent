import uuid
from datetime import datetime

from sqlalchemy import ForeignKey, String, Uuid, func
from sqlalchemy.orm import Mapped, mapped_column

from app.database.base import Base
from app.database.types import UTCDateTime


class Account(Base):
    """Someone who can sign in to the dashboard.

    Not to be confused with `User`, which is a user of an analysed product.
    """

    __tablename__ = "accounts"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)

    # Always stored in lower case.
    email: Mapped[str] = mapped_column(String(255), unique=True, nullable=False)

    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)

    created_at: Mapped[datetime] = mapped_column(
        UTCDateTime, server_default=func.now(6), nullable=False
    )


class LoginSession(Base):
    __tablename__ = "login_sessions"

    # A hash, so a copy of the database can't be used to sign in.
    token_hash: Mapped[str] = mapped_column(String(64), primary_key=True)

    account_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("accounts.id", ondelete="CASCADE"), nullable=False, index=True
    )

    expires_at: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False)
