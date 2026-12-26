"""Accounts, passwords and login sessions."""

import hashlib
import hmac
import secrets
import time
from datetime import datetime, timedelta, timezone
from threading import Lock

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.models.account import Account, LoginSession

SESSION_LENGTH = timedelta(days=14)
MIN_PASSWORD_LENGTH = 12
MAX_PASSWORD_LENGTH = 256

# scrypt settings recommended by OWASP: 16 MB of memory for each guess.
SCRYPT = (2**14, 8, 5)  # n, r, p

MAX_ATTEMPTS = 10
ATTEMPT_WINDOW_SECONDS = 15 * 60


def normalize_email(email: str) -> str:
    return email.strip().lower()


def _scrypt(password: str, salt: bytes, n: int, r: int, p: int) -> bytes:
    return hashlib.scrypt(password.encode(), salt=salt, n=n, r=r, p=p, dklen=32)


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    digest = _scrypt(password, salt, *SCRYPT)
    # The settings are saved too, so they can be raised without breaking old hashes.
    return "$".join(["scrypt", *map(str, SCRYPT), salt.hex(), digest.hex()])


def verify_password(password: str, stored: str) -> bool:
    _, n, r, p, salt, expected = stored.split("$")
    digest = _scrypt(password, bytes.fromhex(salt), int(n), int(r), int(p))
    return hmac.compare_digest(digest, bytes.fromhex(expected))


# Checked when the email is unknown, so both cases take the same time.
_UNKNOWN_ACCOUNT_HASH = hash_password(secrets.token_hex(16))


class AttemptLimiter:
    """Slows down password guessing. Counts are kept in this process only."""

    def __init__(self) -> None:
        self._attempts: dict[tuple[str, str], list[float]] = {}
        self._lock = Lock()

    def allow(self, key: tuple[str, str]) -> bool:
        """Count an attempt, unless there have been too many already."""
        cutoff = time.monotonic() - ATTEMPT_WINDOW_SECONDS
        with self._lock:
            if len(self._attempts) > 10_000:
                self._attempts = {
                    k: times for k, times in self._attempts.items() if times[-1] > cutoff
                }
            recent = [t for t in self._attempts.get(key, []) if t > cutoff]
            if len(recent) >= MAX_ATTEMPTS:
                return False
            self._attempts[key] = [*recent, time.monotonic()]
            return True

    def reset(self, key: tuple[str, str]) -> None:
        with self._lock:
            self._attempts.pop(key, None)


login_attempts = AttemptLimiter()


def _token_hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def check_login(email: str, password: str, db: Session) -> Account | None:
    account = db.scalar(select(Account).where(Account.email == normalize_email(email)))
    stored = account.password_hash if account else _UNKNOWN_ACCOUNT_HASH
    return account if verify_password(password, stored) and account else None


def start_session(account: Account, db: Session) -> str:
    """Save a new session and return its token."""
    now = datetime.now(timezone.utc)
    token = secrets.token_urlsafe(32)
    db.execute(delete(LoginSession).where(LoginSession.expires_at <= now))
    db.add(
        LoginSession(
            token_hash=_token_hash(token),
            account_id=account.id,
            expires_at=now + SESSION_LENGTH,
        )
    )
    db.commit()
    return token


def find_account(token: str | None, db: Session) -> Account | None:
    if not token:
        return None
    return db.scalar(
        select(Account)
        .join(LoginSession, LoginSession.account_id == Account.id)
        .where(
            LoginSession.token_hash == _token_hash(token),
            LoginSession.expires_at > datetime.now(timezone.utc),
        )
    )


def end_session(token: str, db: Session) -> None:
    db.execute(delete(LoginSession).where(LoginSession.token_hash == _token_hash(token)))
    db.commit()


def set_password(account: Account, password: str, db: Session) -> None:
    """Change the password and sign the account out everywhere."""
    account.password_hash = hash_password(password)
    db.execute(delete(LoginSession).where(LoginSession.account_id == account.id))
    db.commit()
