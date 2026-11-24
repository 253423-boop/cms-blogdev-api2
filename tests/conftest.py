import os

os.environ.setdefault("API2_DATABASE_URL", "sqlite://")
os.environ.setdefault("API2_SERVICE_TOKEN", "test-service-token-that-is-at-least-32-chars")
os.environ.setdefault("API2_START_WORKERS", "false")
os.environ.setdefault("API2_API1_BASE_URL", "https://api1.test")
os.environ.setdefault("API2_API1_SERVICE_TOKEN", "test-api1-service-token-that-is-valid")

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.db import Base, get_session
from app.main import app


@pytest.fixture
def session_factory():
    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    yield factory
    engine.dispose()


@pytest.fixture
def client(session_factory):
    def override_session():
        with session_factory() as session:
            yield session

    app.dependency_overrides[get_session] = override_session
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()


@pytest.fixture
def auth_headers():
    return {"Authorization": "Bearer test-service-token-that-is-at-least-32-chars"}
