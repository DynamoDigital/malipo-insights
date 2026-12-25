"""Database engine, session, and the Python-owned AppUser model."""
from datetime import datetime

from sqlalchemy import DateTime, Integer, String, create_engine
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, sessionmaker

from .config import settings

engine = create_engine(settings.db_url, pool_pre_ping=True, pool_recycle=280)
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)


class Base(DeclarativeBase):
    pass


class AppUser(Base):
    """Gateway users. Python-owned — NOT a C#/EF or ontology table."""

    __tablename__ = "app_users"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True, nullable=False)
    # Malipo identity provider: the user's Malipo userId. Null for local-auth users.
    malipo_user_id: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    # password_hash is only used in local auth mode; null for Malipo-authenticated users.
    password_hash: Mapped[str | None] = mapped_column(String(255), nullable=True)
    # tenant scoping: the tenant slug (checkouts.tenant) an admin assigns.
    tenant_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    role: Mapped[str] = mapped_column(String(32), nullable=False, default="user")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


def init_db() -> None:
    Base.metadata.create_all(bind=engine)


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
