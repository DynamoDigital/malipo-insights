"""Malipo auth gateway — FastAPI app wiring."""
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from .config import settings
from .db import init_db
from .routes_admin import router as admin_router
from .routes_auth import router as auth_router
from .routes_benchmark import router as benchmark_router
from .routes_data import router as data_router
from .routes_sparql import router as sparql_router


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()  # create app_users if missing
    yield


app = FastAPI(title="Malipo Gateway", version="0.1.0", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_list,
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth_router)
app.include_router(data_router)
app.include_router(sparql_router)
app.include_router(admin_router)
app.include_router(benchmark_router)


@app.get("/health")
def health():
    return {
        "status": "ok",
        "auth_mode": settings.auth_mode,
        "open_registration": settings.allow_open_registration,
        "scope_mode": settings.scope_mode,
        "k_anon": settings.k_anon,
    }
