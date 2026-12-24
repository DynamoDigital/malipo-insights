"""Auth routes: register (flag-gated), login, me."""
from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, EmailStr
from sqlalchemy import select
from sqlalchemy.orm import Session

from .auth import create_access_token, current_user, hash_password, verify_password
from .config import settings
from .db import AppUser, get_db

router = APIRouter(prefix="/auth", tags=["auth"])


class Credentials(BaseModel):
    email: EmailStr
    password: str
    # Optional self-assigned data scope (e.g. the merchant's KRA PIN). Honored
    # only when ALLOW_SELF_SCOPE is on; ignored otherwise (admins assign scopes).
    tenant_id: str | None = None


class TokenOut(BaseModel):
    access_token: str
    token_type: str = "bearer"


class UserOut(BaseModel):
    id: int
    email: str
    tenant_id: str | None
    role: str


@router.post("/register", response_model=TokenOut)
def register(body: Credentials, db: Session = Depends(get_db)):
    if not settings.allow_open_registration:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Open registration is disabled")
    if len(body.password) < 8:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Password must be at least 8 characters")

    exists = db.scalar(select(AppUser).where(AppUser.email == body.email))
    if exists is not None:
        raise HTTPException(status.HTTP_409_CONFLICT, "Email already registered")

    # Bootstrap: the very first account is an admin (can see all data and assign
    # scopes/roles to everyone who registers after). Everyone else is a plain user.
    first_user = db.scalar(select(AppUser.id).limit(1)) is None
    tenant_id = body.tenant_id if settings.allow_self_scope else None

    user = AppUser(
        email=body.email,
        password_hash=hash_password(body.password),
        role="admin" if first_user else "user",
        tenant_id=tenant_id,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return TokenOut(access_token=create_access_token(user))


@router.post("/login", response_model=TokenOut)
def login(body: Credentials, db: Session = Depends(get_db)):
    user = db.scalar(select(AppUser).where(AppUser.email == body.email))
    if user is None or not verify_password(body.password, user.password_hash):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid email or password")
    return TokenOut(access_token=create_access_token(user))


@router.get("/me", response_model=UserOut)
def me(user: AppUser = Depends(current_user)):
    return UserOut(id=user.id, email=user.email, tenant_id=user.tenant_id, role=user.role)
