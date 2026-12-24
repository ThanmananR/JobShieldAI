import os
from pathlib import Path
from dotenv import dotenv_values
import pytest
from sqlalchemy.engine import make_url
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

def _database_identity(value: str) -> tuple[str | None, int | None, str | None]:
    url = make_url(value)
    return (url.host, url.port, url.database)


# TEST_DATABASE_URL is loaded before any application/worker imports. Never use
# DATABASE_URL as a test fallback, and reject a URL that points at the app DB.
_test_database_url = os.environ.get("TEST_DATABASE_URL")
_dotenv_database_url = dotenv_values(Path(__file__).resolve().parents[1] / ".env").get("DATABASE_URL")
_application_database_urls = [value for value in (_dotenv_database_url, os.environ.get("APPLICATION_DATABASE_URL")) if value]
if not _test_database_url:
    raise RuntimeError("TEST_DATABASE_URL is required for backend tests; refusing to run without a dedicated test database")
else:
    configured_database_url = os.environ.get("DATABASE_URL")
    if configured_database_url and _database_identity(configured_database_url) != _database_identity(_test_database_url):
        _application_database_urls.append(configured_database_url)
    if not _application_database_urls:
        raise RuntimeError("TEST_DATABASE_URL cannot be verified as separate: application DATABASE_URL is unavailable")
    if any(_database_identity(_test_database_url) == _database_identity(value) for value in _application_database_urls):
        raise RuntimeError("TEST_DATABASE_URL must point to a database separate from the application database")
    os.environ["DATABASE_URL"] = _test_database_url

os.environ.setdefault("JWT_SECRET_KEY", "test-only-secret-key-not-for-any-deployment-123456789")

from app.core.config import settings
from app.database.session import Base, get_db
from app.main import app as fastapi_app
import app.models


@pytest.fixture(autouse=True)
def reset_process_local_rate_limiter():
    # Each integration test gets a fresh account with the same synthetic ID;
    # the production in-memory limiter would otherwise leak quota across tests.
    from app.services import rate_limit
    with rate_limit._lock:
        rate_limit._events.clear()
    yield


@pytest.fixture()
def client(monkeypatch):
    # Keep integration tests deterministic when the developer .env contains live provider keys.
    monkeypatch.setattr(settings, "llm_provider", "none")
    monkeypatch.setattr(settings, "openai_api_key", None)
    monkeypatch.setattr(settings, "gemini_api_key", None)
    monkeypatch.setattr(settings, "tavily_api_key", None)
    engine = create_engine(_test_database_url, pool_pre_ping=True)
    if any(_database_identity(str(engine.url)) == _database_identity(value) for value in _application_database_urls):
        raise RuntimeError("Refusing to create test tables in the application database")
    Base.metadata.create_all(engine)
    TestingSession = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    def override_db():
        session = TestingSession()
        try:
            yield session
        finally:
            session.close()
    fastapi_app.dependency_overrides[get_db] = override_db
    try:
        with TestClient(fastapi_app) as test_client:
            yield test_client
    finally:
        fastapi_app.dependency_overrides.clear()
        Base.metadata.drop_all(engine)
        engine.dispose()


@pytest.fixture()
def account(client):
    response = client.post("/api/auth/register", json={"full_name":"Test User", "email":"user@example.com", "password":"long-test-password"})
    assert response.status_code == 201
    return {"token":response.json()["access_token"], "headers":{"Authorization":f"Bearer {response.json()['access_token']}"}}
