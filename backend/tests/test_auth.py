import pytest

from app.core.security import COOKIE_NAME
from tests.conftest import TEST_PASSWORD


@pytest.mark.parametrize("path", ["buyers", "products", "jobs", "dashboard", "settings", "audit", "exports/workbook"])
def test_protected_reads_require_auth(client, path):
    assert client.get(f"/api/v1/{path}").status_code == 401


def test_session_cookie_and_logout(signed_in):
    response = signed_in.get("/api/v1/auth/me")
    assert response.json()["role"] == "admin"
    assert response.headers["cache-control"] == "no-store"
    assert signed_in.cookies.get(COOKIE_NAME)
    assert signed_in.post("/api/v1/auth/logout").status_code == 204
    assert signed_in.get("/api/v1/auth/me").status_code == 401


def test_csrf_and_origin_required(signed_in, product_payload):
    token = signed_in.headers.pop("X-CSRF-Token")
    assert signed_in.post("/api/v1/products", json=product_payload).status_code == 403
    signed_in.headers["X-CSRF-Token"] = token
    response = signed_in.post("/api/v1/products", json=product_payload,
                              headers={"Origin": "https://attacker.example"})
    assert response.status_code == 403
    assert signed_in.post("/api/v1/products", json=product_payload,
                          headers={"Origin": "http://127.0.0.1:5173"}).status_code == 201


@pytest.mark.parametrize("role", ["viewer", "sales"])
def test_readonly_roles_cannot_mutate(client, role, product_payload):
    result = client.post("/api/v1/auth/login", json={"email": f"{role}@example.com", "password": TEST_PASSWORD})
    client.headers["X-CSRF-Token"] = result.json()["csrf_token"]
    assert client.get("/api/v1/products").status_code == 200
    assert client.post("/api/v1/products", json=product_payload).status_code == 403
    assert client.get("/api/v1/audit").status_code == 403


def test_invalid_login_and_throttle(client):
    for _ in range(10):
        assert client.post("/api/v1/auth/login", json={"email": "missing@example.com", "password": "bad"}).status_code == 401
    assert client.post("/api/v1/auth/login", json={"email": "missing@example.com", "password": "bad"}).status_code == 429


def test_password_whitespace_is_not_trimmed(client):
    result = client.post("/api/v1/auth/login", json={"email": "admin@example.com", "password": f" {TEST_PASSWORD} "})
    assert result.status_code == 401


def test_no_secret_settings(signed_in):
    settings = signed_in.get("/api/v1/settings").json()
    assert settings["groq_enabled"] is False
    assert settings["outreach_enabled"] is False
    assert "api_key" not in str(settings)


def test_unknown_api_does_not_return_spa(client):
    assert client.get("/api/unknown").status_code == 404
    assert client.get("/api/health").json()["status"] == "ok"
    assert client.get("/api/health", headers={"Host": "evil.example"}).status_code == 400


def test_revoke_all_sessions(signed_in):
    assert signed_in.delete("/api/v1/auth/sessions").status_code == 204
    assert signed_in.get("/api/v1/auth/me").status_code == 401


def test_chunked_body_limit(client):
    response = client.post("/api/v1/auth/login", content=iter([b"x" * 70_000, b"x" * 70_000]),
                           headers={"Content-Type": "application/json"})
    assert response.status_code == 413