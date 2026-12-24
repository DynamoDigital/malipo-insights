"""Scoped graph endpoint — the dashboard's only data source.

The gateway owns the query (see scope.py) and restricts it to the caller's
assigned scope before forwarding to the internal Ontop. The client supplies no
SPARQL, so scoping cannot be bypassed.
"""
import httpx
from fastapi import APIRouter, Depends, HTTPException, Response, status

from .auth import current_user
from .config import settings
from .db import AppUser
from .scope import NoScopeAssigned, build_graph_query

router = APIRouter(tags=["data"])


async def run_sparql(query: str) -> Response:
    """POST a query to the internal Ontop endpoint and relay its response."""
    try:
        async with httpx.AsyncClient(timeout=30) as client:
            upstream = await client.post(
                settings.ontop_url,
                data={"query": query},
                headers={"Accept": "application/sparql-results+json"},
            )
    except httpx.HTTPError as exc:
        raise HTTPException(status.HTTP_502_BAD_GATEWAY, f"Ontop unreachable: {exc}")

    return Response(
        content=upstream.content,
        status_code=upstream.status_code,
        media_type=upstream.headers.get("content-type", "application/sparql-results+json"),
    )


@router.get("/graph")
async def graph(user: AppUser = Depends(current_user)):
    try:
        query = build_graph_query(user)
    except NoScopeAssigned:
        raise HTTPException(
            status.HTTP_403_FORBIDDEN,
            "Your account has no data scope assigned yet. Ask an admin to assign one.",
        )
    return await run_sparql(query)
