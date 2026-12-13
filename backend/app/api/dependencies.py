import secrets
from collections.abc import Generator
from typing import Annotated

from fastapi import Depends, HTTPException, Request
from sqlalchemy.orm import Session

from app.core.database import now
from app.core.security import COOKIE_NAME, digest
from app.models import SessionToken, User


def get_db(request: Request) -> Generator[Session, None, None]:
    with request.app.state.sessions() as session:
        yield session


DB = Annotated[Session, Depends(get_db)]


def current_user(request: Request, db: DB) -> User:
    token = request.cookies.get(COOKIE_NAME, "")
    record = db.get(SessionToken, digest(token)) if token else None
    if not record or record.expires_at <= now():
        raise HTTPException(401, "Sign in to continue.")
    user = db.get(User, record.user_id)
    if not user or not user.active:
        raise HTTPException(401, "Account is unavailable.")
    if request.method not in {"GET", "HEAD", "OPTIONS"}:
        csrf = request.headers.get("X-CSRF-Token", "")
        if not secrets.compare_digest(csrf, record.csrf_token):
            raise HTTPException(403, "Invalid CSRF token. Refresh and try again.")
    request.state.session = record
    return user


CurrentUser = Annotated[User, Depends(current_user)]


def editor(user: CurrentUser) -> User:
    if user.role not in {"admin", "analyst"}:
        raise HTTPException(403, "An administrator or analyst role is required.")
    return user


def admin(user: CurrentUser) -> User:
    if user.role != "admin":
        raise HTTPException(403, "Administrator access required.")
    return user


Editor = Annotated[User, Depends(editor)]
Admin = Annotated[User, Depends(admin)]