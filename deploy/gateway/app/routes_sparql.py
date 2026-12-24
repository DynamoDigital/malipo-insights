"""Raw SPARQL passthrough — ADMIN ONLY.

Regular users must go through /graph (scoped). Arbitrary SPARQL cannot be scoped
reliably, so it is restricted to admins who are already allowed to see all data.
This keeps the endpoint available for debugging/exploration without opening a
scope-bypass hole for ordinary users.
"""
from fastapi import APIRouter, Depends, Form

from .auth import require_admin
from .db import AppUser
from .routes_data import run_sparql

router = APIRouter(tags=["sparql"])


@router.post("/sparql")
async def sparql(query: str = Form(...), _: AppUser = Depends(require_admin)):
    return await run_sparql(query)
