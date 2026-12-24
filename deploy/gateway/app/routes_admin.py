"""Admin-only user management: list users, assign data scope / role.

An admin uses these to attach each user to their merchant (the KRA PIN that
app_users.tenant_id holds in biller mode) and to promote other admins.
"""
from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from .auth import require_admin
from .db import AppUser, get_db

router = APIRouter(prefix="/admin", tags=["admin"], dependencies=[Depends(require_admin)])


class UserRow(BaseModel):
    id: int
    email: str
    tenant_id: str | None
    role: str


class UserPatch(BaseModel):
    # Both optional; only provided fields are changed. tenant_id="" clears it.
    tenant_id: str | None = None
    role: str | None = None


@router.get("/users", response_model=list[UserRow])
def list_users(db: Session = Depends(get_db)):
    users = db.scalars(select(AppUser).order_by(AppUser.id)).all()
    return [UserRow(id=u.id, email=u.email, tenant_id=u.tenant_id, role=u.role) for u in users]


@router.patch("/users/{user_id}", response_model=UserRow)
def update_user(user_id: int, body: UserPatch, db: Session = Depends(get_db)):
    user = db.get(AppUser, user_id)
    if user is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "User not found")

    fields = body.model_dump(exclude_unset=True)
    if "role" in fields:
        if fields["role"] not in ("user", "admin"):
            raise HTTPException(status.HTTP_400_BAD_REQUEST, "role must be 'user' or 'admin'")
        user.role = fields["role"]
    if "tenant_id" in fields:
        # Empty string clears the scope (user then sees nothing until reassigned).
        user.tenant_id = fields["tenant_id"] or None

    db.commit()
    db.refresh(user)
    return UserRow(id=user.id, email=user.email, tenant_id=user.tenant_id, role=user.role)
