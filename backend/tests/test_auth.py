from tests.conftest import make_client, register


def test_register_login_me_logout(client):
    data = register(client)
    assert data["user"]["email"] == "alice@example.com"
    assert "aspen_session" in client.cookies

    me = client.get("/api/auth/me")
    assert me.status_code == 200
    assert me.json()["full_name"] == "Test User"

    assert client.post("/api/auth/logout").status_code == 204
    assert client.get("/api/auth/me").status_code == 401

    r = client.post("/api/auth/login", json={"email": "ALICE@example.com", "password": "Sup3r-secret!"})
    assert r.status_code == 200
    assert client.get("/api/auth/me").status_code == 200


def test_bearer_token_auth_and_revocation(client):
    token = register(client)["access_token"]
    api = make_client()
    hdr = {"Authorization": f"Bearer {token}"}
    assert api.get("/api/auth/me", headers=hdr).status_code == 200
    client.post("/api/auth/logout")  # revokes the same session
    assert api.get("/api/auth/me", headers=hdr).status_code == 401


def test_duplicate_and_bad_credentials(client):
    register(client)
    other = make_client()
    r = other.post("/api/auth/register", json={"email": "alice@example.com", "password": "Sup3r-secret!"})
    assert r.status_code == 409
    assert other.post("/api/auth/login", json={"email": "alice@example.com", "password": "wrong-pass-1"}).status_code == 401
    assert other.post("/api/auth/login", json={"email": "nobody@example.com", "password": "wrong-pass-1"}).status_code == 401


def test_weak_password_and_bad_email_rejected(client):
    assert client.post("/api/auth/register", json={"email": "x@example.com", "password": "short"}).status_code == 422
    assert client.post("/api/auth/register", json={"email": "x@example.com", "password": "12345678901"}).status_code == 422
    assert client.post("/api/auth/register", json={"email": "not-an-email", "password": "Sup3r-secret!"}).status_code == 422


def test_csrf_header_required_for_cookie_writes(client):
    register(client)
    from fastapi.testclient import TestClient

    from app.main import app

    bare = TestClient(app)
    bare.cookies = client.cookies
    assert bare.get("/api/auth/me").status_code == 200  # safe method OK
    assert bare.post("/api/projects", json={"name": "x"}).status_code == 403


def test_profile_update_validates_domains(user_client):
    r = user_client.patch("/api/auth/me", json={"domains": ["energy_sustainability", "petroleum"], "institution": "IIT"})
    assert r.status_code == 200
    assert r.json()["profile"]["domains"] == ["energy_sustainability", "petroleum"]
    assert user_client.patch("/api/auth/me", json={"domains": ["astrology"]}).status_code == 422


def test_email_verification_flow(client, caplog):
    import logging
    import re

    caplog.set_level(logging.INFO)
    register(client, "bob@example.com")
    link = next(r.getMessage() for r in caplog.records if "verify-email?token=" in r.getMessage())
    token = re.search(r"token=([\w-]+)", link).group(1)
    assert client.post("/api/auth/verify-email", json={"token": "bogus"}).status_code == 400
    assert client.post("/api/auth/verify-email", json={"token": token}).status_code == 204
    assert client.get("/api/auth/me").json()["email_verified"] is True
    assert client.post("/api/auth/verify-email", json={"token": token}).status_code == 400  # single use


def test_rate_limit_on_login(client, monkeypatch):
    from app.core.config import get_settings

    monkeypatch.setattr(get_settings(), "rate_limit_auth_per_min", 3)
    codes = [client.post("/api/auth/login", json={"email": "a@example.com", "password": "x1234567"}).status_code for _ in range(5)]
    assert codes[:3] == [401, 401, 401]
    assert codes[3] == 429


def test_health_and_config(client):
    assert client.get("/api/health").json()["database"] == "ok"
    cfg = client.get("/api/config").json()
    assert cfg["llm"]["configured"] is False
    assert len(client.get("/api/domains").json()["domains"]) == 7
