from tests.conftest import TEST_PASSWORD

NEW_PASSWORD = "brand-new-password-456"


def find(client, email):
    return next(u for u in client.get("/api/v1/users").json() if u["email"] == email)


def test_non_admin_cannot_manage_users(client):
    result = client.post("/api/v1/auth/login", json={"email": "analyst@example.com", "password": TEST_PASSWORD})
    client.headers["X-CSRF-Token"] = result.json()["csrf_token"]
    assert client.get("/api/v1/users").status_code == 403
    assert client.post("/api/v1/users", json={"email": "x@example.com", "role": "viewer",
                                              "password": NEW_PASSWORD}).status_code == 403


def test_admin_creates_and_new_user_can_sign_in(signed_in, app):
    created = signed_in.post("/api/v1/users", json={"email": "New.User@Example.com", "role": "sales",
                                                    "password": NEW_PASSWORD})
    assert created.status_code == 201 and created.json()["email"] == "new.user@example.com"
    assert "password" not in str(created.json()).lower()
    dup = signed_in.post("/api/v1/users", json={"email": "new.user@example.com", "role": "sales",
                                                "password": NEW_PASSWORD})
    assert dup.status_code == 409
    short = signed_in.post("/api/v1/users", json={"email": "s@example.com", "role": "sales", "password": "short"})
    assert short.status_code == 422
    from fastapi.testclient import TestClient
    with TestClient(app) as other:
        login = other.post("/api/v1/auth/login", json={"email": "new.user@example.com", "password": NEW_PASSWORD})
        assert login.status_code == 200 and login.json()["role"] == "sales"


def test_role_change_disable_and_reset(signed_in, app):
    viewer = find(signed_in, "viewer@example.com")
    assert signed_in.patch(f"/api/v1/users/{viewer['id']}", json={"role": "analyst"}).json()["role"] == "analyst"
    assert signed_in.post(f"/api/v1/users/{viewer['id']}/password", json={"password": NEW_PASSWORD}).status_code == 204
    from fastapi.testclient import TestClient
    with TestClient(app) as other:
        assert other.post("/api/v1/auth/login", json={"email": "viewer@example.com", "password": TEST_PASSWORD}).status_code == 401
        assert other.post("/api/v1/auth/login", json={"email": "viewer@example.com", "password": NEW_PASSWORD}).status_code == 200
    assert signed_in.patch(f"/api/v1/users/{viewer['id']}", json={"active": False}).json()["active"] is False
    with TestClient(app) as other:
        assert other.post("/api/v1/auth/login", json={"email": "viewer@example.com", "password": NEW_PASSWORD}).status_code == 401
    assert signed_in.patch(f"/api/v1/users/{viewer['id']}", json={"active": True}).json()["active"] is True


def test_admin_cannot_lock_themselves_out(signed_in):
    me = find(signed_in, "admin@example.com")
    assert signed_in.patch(f"/api/v1/users/{me['id']}", json={"role": "viewer"}).status_code == 409
    assert signed_in.patch(f"/api/v1/users/{me['id']}", json={"active": False}).status_code == 409
    assert signed_in.delete(f"/api/v1/users/{me['id']}").status_code == 409


def test_delete_only_unused_accounts(signed_in, app):
    from fastapi.testclient import TestClient
    sales = find(signed_in, "sales@example.com")
    with TestClient(app) as other:  # signing in writes an audit row attributed to the user
        assert other.post("/api/v1/auth/login", json={"email": "sales@example.com", "password": TEST_PASSWORD}).status_code == 200
    assert signed_in.delete(f"/api/v1/users/{sales['id']}").status_code == 409  # has history: disable instead
    assert find(signed_in, "sales@example.com")
    mistake = signed_in.post("/api/v1/users", json={"email": "oops@example.com", "role": "viewer", "password": NEW_PASSWORD}).json()
    assert signed_in.delete(f"/api/v1/users/{mistake['id']}").status_code == 204
    assert all(u["email"] != "oops@example.com" for u in signed_in.get("/api/v1/users").json())
    assert signed_in.delete(f"/api/v1/users/{mistake['id']}").status_code == 404


def test_passwords_are_not_trimmed(signed_in, app):
    from fastapi.testclient import TestClient
    spaced = "  spaced password 789  "
    assert signed_in.post("/api/v1/users", json={"email": " pad@example.com ", "role": "viewer", "password": spaced}).status_code == 201
    user = find(signed_in, "pad@example.com")
    with TestClient(app) as other:
        assert other.post("/api/v1/auth/login", json={"email": "pad@example.com", "password": spaced}).status_code == 200
    assert signed_in.post(f"/api/v1/users/{user['id']}/password", json={"password": spaced + " "}).status_code == 204
    with TestClient(app) as other:
        assert other.post("/api/v1/auth/login", json={"email": "pad@example.com", "password": spaced + " "}).status_code == 200
    assert signed_in.patch("/api/v1/users/does-not-exist", json={"active": False}).status_code == 404
    assert signed_in.post("/api/v1/users/does-not-exist/password", json={"password": NEW_PASSWORD}).status_code == 404