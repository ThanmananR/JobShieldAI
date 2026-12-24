from sqlalchemy import create_engine
from sqlalchemy.engine import make_url
from sqlalchemy.orm import DeclarativeBase, sessionmaker
from sqlalchemy.pool import NullPool
from app.core.config import settings


class Base(DeclarativeBase):
    pass


def engine_pool_options(database_url: str) -> dict:
    host = (make_url(database_url).host or "").lower()
    options = {"pool_pre_ping": True}
    if host.endswith(".neon.tech") and "-pooler." in host:
        # Neon already pools server connections for this endpoint.
        options["poolclass"] = NullPool
    else:
        options.update(pool_size=3, max_overflow=0, pool_timeout=30, pool_recycle=900)
    return options


engine = create_engine(settings.database_url, **engine_pool_options(settings.database_url))
SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
