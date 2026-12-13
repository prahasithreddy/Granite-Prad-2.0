import secrets

from fastapi import APIRouter, HTTPException, Request, Response
from sqlalchemy import delete, select, text

from app.api.dependencies import DB, CurrentUser
from app.api.schemas import LoginInput
from app.core.database import now
from app.core.security import COOKIE_NAME, DUMMY_HASH, digest, future, verify_password
from app.models import LoginAttempt, SessionToken, User
from app.services.audit import audit

router = APIRouter(prefix="/auth", tags=["authentication"])


def public_user(user: User, csrf: str):
    return {"id": user.id, "email": user.email, "role": user.role, "csrf_token": csrf}


@router.post("/login")
def login(payload: LoginInput, request: Request, response: Response, db: DB):
    email = str(payload.email).lower()
    peer = request.client.host if request.client else "local"
    keys = [digest(f"account:{email}"), digest(f"peer:{peer}")]
    db.execute(text("BEGIN IMMEDIATE"))
    for key in keys:
        attempt = db.get(LoginAttempt, key)
        cutoff = future(minutes=-15)
        if not attempt:
            attempt = LoginAttempt(key=key, attempts=0, window_start=now())
            db.add(attempt)
        elif attempt.window_start < cutoff:
            attempt.attempts, attempt.window_start = 0, now()
        limit = 10 if key == keys[0] else 40
        if attempt.attempts >= limit:
            db.rollback()
            raise HTTPException(429, "Too many sign-in attempts. Try again in 15 minutes.")
        attempt.attempts += 1
    db.commit()
    user = db.scalar(select(User).where(User.email == email))
    valid = verify_password(user.password_hash if user else DUMMY_HASH, payload.password)
    if not user or not valid or not user.active:
        raise HTTPException(401, "Invalid email or password.")
    old = request.cookies.get(COOKIE_NAME)
    if old:
        db.execute(delete(SessionToken).where(SessionToken.token_hash == digest(old)))
    db.execute(delete(SessionToken).where(SessionToken.expires_at <= now()))
    token, csrf = secrets.token_urlsafe(48), secrets.token_urlsafe(32)
    settings = request.app.state.settings
    db.add(SessionToken(token_hash=digest(token), user_id=user.id, csrf_token=csrf,
                        expires_at=future(hours=settings.session_hours)))
    audit(db, user.id, "auth.login", "user", user.id)
    db.commit()
    response.set_cookie(COOKIE_NAME, token, httponly=True, samesite="strict",
                        secure=settings.secure_cookies, max_age=settings.session_hours * 3600,
                        path="/api")
    return public_user(user, csrf)


@router.get("/me")
def me(request: Request, user: CurrentUser):
    return public_user(user, request.state.session.csrf_token)


@router.post("/logout", status_code=204)
def logout(request: Request, response: Response, user: CurrentUser, db: DB):
    db.delete(request.state.session)
    audit(db, user.id, "auth.logout", "user", user.id)
    db.commit()
    response.delete_cookie(COOKIE_NAME, path="/api")


@router.delete("/sessions", status_code=204)
def revoke_sessions(response: Response, user: CurrentUser, db: DB):
    db.execute(delete(SessionToken).where(SessionToken.user_id == user.id))
    audit(db, user.id, "auth.all_sessions_revoked", "user", user.id)
    db.commit()
    response.delete_cookie(COOKIE_NAME, path="/api")