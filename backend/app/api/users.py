from typing import Literal

from fastapi import APIRouter, HTTPException
from pydantic import ConfigDict, EmailStr, Field, field_validator
from sqlalchemy import delete, func, select
from sqlalchemy.exc import IntegrityError

from app.api.dependencies import DB, Admin
from app.api.schemas import Input
from app.core.security import hasher
from app.models import Audit, DiscoveryRun, EmailLog, Job, SessionToken, User
from app.services.audit import audit

router = APIRouter(prefix="/users", tags=["users"])

Role = Literal["admin", "analyst", "sales", "viewer"]


class CreateUserInput(Input):
    # Passwords are opaque: never trim them (login doesn't), or users get locked out.
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=False)
    email: EmailStr
    role: Role
    password: str = Field(min_length=12, max_length=256)

    @field_validator("email", mode="before")
    @classmethod
    def strip_email(cls, value):
        return value.strip() if isinstance(value, str) else value


class UpdateUserInput(Input):
    role: Role | None = None
    active: bool | None = None


class ResetPasswordInput(Input):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=False)
    password: str = Field(min_length=12, max_length=256)


def user_dict(user: User) -> dict:
    return {"id": user.id, "email": user.email, "role": user.role, "active": user.active,
            "created_at": user.created_at}


def get_user(db: DB, user_id: str) -> User:
    user = db.get(User, user_id)
    if not user:
        raise HTTPException(404, "User not found.")
    return user


def revoke_sessions(db: DB, user_id: str) -> None:
    db.execute(delete(SessionToken).where(SessionToken.user_id == user_id))


@router.get("")
def list_users(db: DB, admin: Admin):
    return [user_dict(u) for u in db.scalars(select(User).order_by(User.created_at))]


@router.post("", status_code=201)
def create_user(payload: CreateUserInput, db: DB, admin: Admin):
    email = str(payload.email).strip().lower()
    if db.scalar(select(User).where(User.email == email)):
        raise HTTPException(409, "An account with that email already exists.")
    user = User(email=email, password_hash=hasher.hash(payload.password), role=payload.role)
    db.add(user)
    db.flush()
    audit(db, admin.id, "user.created", "user", user.id)
    db.commit()
    return user_dict(user)


@router.patch("/{user_id}")
def update_user(user_id: str, payload: UpdateUserInput, db: DB, admin: Admin):
    user = get_user(db, user_id)
    if user.id == admin.id and (
        (payload.role is not None and payload.role != user.role)
        or payload.active is False
    ):
        raise HTTPException(409, "You cannot change your own role or disable your own account.")
    if payload.role is not None and payload.role != user.role:
        user.role = payload.role
        audit(db, admin.id, "user.role_changed", "user", user.id)
    if payload.active is not None and payload.active != user.active:
        user.active = payload.active
        if not user.active:
            revoke_sessions(db, user.id)
        audit(db, admin.id, "user.enabled" if user.active else "user.disabled", "user", user.id)
    db.commit()
    return user_dict(user)


@router.post("/{user_id}/password", status_code=204)
def reset_password(user_id: str, payload: ResetPasswordInput, db: DB, admin: Admin):
    user = get_user(db, user_id)
    user.password_hash = hasher.hash(payload.password)
    revoke_sessions(db, user.id)
    audit(db, admin.id, "user.password_reset", "user", user.id)
    db.commit()


@router.delete("/{user_id}", status_code=204)
def delete_user(user_id: str, db: DB, admin: Admin):
    user = get_user(db, user_id)
    if user.id == admin.id:
        raise HTTPException(409, "You cannot delete your own account.")
    # Only accounts with no activity can be removed (e.g. created by mistake). Anyone who has
    # signed in or acted has history that must stay attributable, so they are disabled instead.
    def used(model) -> bool:
        return bool(db.scalar(select(func.count()).select_from(model).where(model.actor_id == user.id)))
    if any(used(m) for m in (Audit, Job, DiscoveryRun, EmailLog)):
        raise HTTPException(409, "This user has activity on record, so deleting would erase who did what. Disable the account instead.")
    revoke_sessions(db, user.id)
    entity_id = user.id
    try:
        db.delete(user)
        db.flush()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "This user is referenced by other records. Disable the account instead.")
    audit(db, admin.id, "user.deleted", "user", entity_id)
    db.commit()
