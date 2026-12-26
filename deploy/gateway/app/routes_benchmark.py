"""Cross-tenant benchmark endpoint (k-anonymized).

GET /benchmark returns, per item cluster the caller participates in, their own
price/volume vs the peer aggregate — but only where the peer aggregate clears
the k-anonymity gate (see benchmark.py). The caller supplies no query and their
tenant comes from the JWT, so the privacy boundary can't be bypassed.
"""
from fastapi import APIRouter, Depends, HTTPException, status

from .auth import current_user
from .benchmark import NoScopeAssigned, compute_benchmark
from .db import AppUser

router = APIRouter(tags=["benchmark"])


@router.get("/benchmark")
def benchmark(user: AppUser = Depends(current_user)):
    try:
        return compute_benchmark(user)
    except NoScopeAssigned:
        raise HTTPException(
            status.HTTP_403_FORBIDDEN,
            "Your account has no data scope assigned yet. Ask an admin to assign one.",
        )
