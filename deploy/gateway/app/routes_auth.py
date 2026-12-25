"""Auth routes.

Two modes (settings.auth_mode):
  - "malipo" (default): Malipo is the identity provider. Registration is a 2-step
    OTP flow proxied to Malipo; login authenticates against Malipo. On success the
    gateway upserts a LOCAL profile (app_users, keyed by email) that holds the
    tenant + role, and mints its OWN session JWT for /graph + /sparql.
  - "local": the gateway's own bcrypt + JWT accounts (offline/legacy).

Gateway ADMIN is granted to emails in settings.admin_emails (the Dynamo system
admins) OR to anyone an admin has promoted via /admin — never by signup order.
"""
from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, EmailStr
from sqlalchemy import select
from sqlalchemy.orm import Session

from . import malipo
from .auth import create_access_token, current_user, hash_password, verify_password
from .config import settings
from .db import AppUser, get_db

router = APIRouter(prefix="/auth", tags=["auth"])


# ── models ───────────────────────────────────────────────────────────────────
class TokenOut(BaseModel):
    access_token: str
    token_type: str = "bearer"


class UserOut(BaseModel):
    id: int
    email: str
    tenant_id: str | None
    role: str


class LoginIn(BaseModel):
    email: EmailStr  # gateway login uses email as the identifier
    password: str


class RegisterRequestIn(BaseModel):
    firstName: str
    lastName: str
    phoneNumber: str
    email: EmailStr
    password: str | None = None
    idNumber: str | None = None
    marketingConsent: bool = False
    otpChannel: str = "EMAIL"  # SMS | EMAIL


class ValidateIn(BaseModel):
    email: EmailStr
    otp: str


class ResendIn(BaseModel):
    email: EmailStr
    otpChannel: str = "EMAIL"


# local-mode only
class Credentials(BaseModel):
    email: EmailStr
    password: str


# ── helpers ──────────────────────────────────────────────────────────────────
def _upsert_profile(db: Session, email: str, malipo_user_id: str | None) -> AppUser:
    """Local profile for a Malipo user. Admin membership is recomputed from
    admin_emails on every login (additive — never demotes a manual admin)."""
    email = email.strip().lower()
    user = db.scalar(select(AppUser).where(AppUser.email == email))
    if user is None:
        user = AppUser(email=email, malipo_user_id=malipo_user_id, role="user")
        db.add(user)
    if malipo_user_id and not user.malipo_user_id:
        user.malipo_user_id = malipo_user_id
    if email in settings.admin_email_set and user.role != "admin":
        user.role = "admin"
    db.commit()
    db.refresh(user)
    return user


# ── Malipo-mode registration (2-step OTP) ──────────────────────────────────────
@router.post("/register/request")
async def register_request(body: RegisterRequestIn):
    if settings.auth_mode != "malipo":
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Registration request is Malipo-mode only")
    return await malipo.register_request(body.model_dump())


@router.post("/register/validate")
async def register_validate(body: ValidateIn, db: Session = Depends(get_db)):
    if settings.auth_mode != "malipo":
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Validate is Malipo-mode only")
    result = await malipo.register_validate(str(body.email), body.otp)
    # create the local profile stub (tenant assigned later by an admin)
    _upsert_profile(db, str(body.email), result.get("userId"))
    return result


@router.post("/register/resend")
async def register_resend(body: ResendIn):
    if settings.auth_mode != "malipo":
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Resend is Malipo-mode only")
    return await malipo.resend_otp(str(body.email), body.otpChannel)


# ── login (both modes) ─────────────────────────────────────────────────────────
@router.post("/login", response_model=TokenOut)
async def login(body: LoginIn, db: Session = Depends(get_db)):
    if settings.auth_mode == "malipo":
        tokens = await malipo.login(str(body.email), body.password)  # raises on bad creds
        user = _upsert_profile(db, str(body.email), tokens.get("userId"))
        return TokenOut(access_token=create_access_token(user))
    # local mode
    user = db.scalar(select(AppUser).where(AppUser.email == str(body.email).lower()))
    if user is None or not user.password_hash or not verify_password(body.password, user.password_hash):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid email or password")
    return TokenOut(access_token=create_access_token(user))


# ── local-mode registration (kept for offline/legacy) ──────────────────────────
@router.post("/register", response_model=TokenOut)
def register_local(body: Credentials, db: Session = Depends(get_db)):
    if settings.auth_mode != "local":
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Use /auth/register/request (Malipo mode)")
    if not settings.allow_open_registration:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Open registration is disabled")
    if len(body.password) < 8:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Password must be at least 8 characters")
    email = str(body.email).lower()
    if db.scalar(select(AppUser).where(AppUser.email == email)) is not None:
        raise HTTPException(status.HTTP_409_CONFLICT, "Email already registered")
    first_user = db.scalar(select(AppUser.id).limit(1)) is None
    role = "admin" if (first_user or email in settings.admin_email_set) else "user"
    user = AppUser(email=email, password_hash=hash_password(body.password), role=role)
    db.add(user)
    db.commit()
    db.refresh(user)
    return TokenOut(access_token=create_access_token(user))


@router.get("/me", response_model=UserOut)
def me(user: AppUser = Depends(current_user)):
    return UserOut(id=user.id, email=user.email, tenant_id=user.tenant_id, role=user.role)
