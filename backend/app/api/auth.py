from fastapi import APIRouter, Cookie, Depends, HTTPException, Request, Response, status
from sqlalchemy.orm import Session

from app.config.settings import get_settings
from app.database.session import get_db
from app.models.account import Account
from app.schemas.auth import AccountResponse, LoginRequest
from app.services import auth

# Browsers share cookies between all ports of localhost, so other local projects
# would overwrite a common name.
COOKIE = "product_intelligence_session"
COOKIE_OPTIONS = {
    "httponly": True,
    "samesite": "lax",
    # Browsers refuse secure cookies on plain http, which local use needs.
    "secure": get_settings().frontend_url.startswith("https://"),
    "path": "/",
}

router = APIRouter(prefix="/auth", tags=["Sign in"])


def current_account(
    session: str | None = Cookie(None, alias=COOKIE), db: Session = Depends(get_db)
) -> Account | None:
    return auth.find_account(session, db)


def require_account(account: Account | None = Depends(current_account)) -> Account:
    if account is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Sign in to continue.")
    return account


def protect_changes(
    request: Request, account: Account | None = Depends(current_account)
) -> None:
    """Anyone may look; only accounts may change something."""
    if request.method not in ("GET", "HEAD"):
        require_account(account)


@router.post("/login", response_model=AccountResponse)
def login(
    credentials: LoginRequest,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
):
    address = request.client.host if request.client else ""
    key = (auth.normalize_email(credentials.email), address)
    if not auth.login_attempts.allow(key):
        raise HTTPException(
            status.HTTP_429_TOO_MANY_REQUESTS,
            "Too many attempts. Wait 15 minutes, then try again.",
        )
    account = auth.check_login(credentials.email, credentials.password, db)
    if account is None:
        raise HTTPException(
            status.HTTP_401_UNAUTHORIZED, "That email and password don't match an account."
        )
    auth.login_attempts.reset(key)
    response.set_cookie(
        COOKIE,
        auth.start_session(account, db),
        max_age=int(auth.SESSION_LENGTH.total_seconds()),
        **COOKIE_OPTIONS,
    )
    return account


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout(
    response: Response,
    session: str | None = Cookie(None, alias=COOKIE),
    db: Session = Depends(get_db),
):
    if session:
        auth.end_session(session, db)
    response.delete_cookie(COOKIE, **COOKIE_OPTIONS)


@router.get("/me", response_model=AccountResponse | None)
def me(account: Account | None = Depends(current_account)):
    """The signed-in account, or null."""
    return account
