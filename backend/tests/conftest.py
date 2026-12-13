import pytest
from fastapi.testclient import TestClient

from app.cli import migrate
from app.core.config import Settings
from app.core.security import hasher
from app.main import create_app
from app.models import User

TEST_PASSWORD = "fixture-only-password-123"


@pytest.fixture
def app(tmp_path):
    settings = Settings(database_path=tmp_path / "test.sqlite3", groq_api_key="", groq_model="",
                        frontend_dist=tmp_path / "no-frontend", _env_file=None)
    application = create_app(settings)
    migrate(application.state.engine)
    with application.state.sessions() as db:
        for role in ["admin", "analyst", "sales", "viewer"]:
            db.add(User(email=f"{role}@example.com", role=role,
                        password_hash=hasher.hash(TEST_PASSWORD)))
        db.commit()
    yield application
    application.state.engine.dispose()


@pytest.fixture
def client(app):
    with TestClient(app) as instance:
        yield instance


@pytest.fixture
def signed_in(client):
    result = client.post("/api/v1/auth/login", json={"email": "admin@example.com", "password": TEST_PASSWORD})
    assert result.status_code == 200
    client.headers["X-CSRF-Token"] = result.json()["csrf_token"]
    return client


@pytest.fixture
def buyer_payload():
    return {"name": "Synthetic Test Stone", "country": "GB", "website": "https://example.com",
            "description": "Synthetic test fixture, not a real lead.",
            "source_url": "https://example.com/products",
            "source_excerpt": "Synthetic fixture describing granite slabs and stone surfaces."}


@pytest.fixture
def product_payload():
    return {"name": "Test slabs", "category": "Slabs", "search_keywords": ["granite slabs"],
            "target_countries": ["GB", "IN"], "status": "active"}