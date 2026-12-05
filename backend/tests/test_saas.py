"""Phase 6: plans and daily limits, personal API keys, admin dashboard."""

import uuid

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from app.core import plans
from app.core.config import get_settings
from app.db.session import SessionLocal
from app.main import app
from app.models import UsageRecord, User
from tests.conftest import make_client, make_pdf, register
from tests.test_documents_rag import upload


def set_user(email: str, **fields) -> None:
    with SessionLocal() as db:
        u = db.scalar(select(User).where(User.email == email))
        for k, v in fields.items():
            setattr(u, k, v)
        db.commit()


def add_usage(email: str, n: int, kind: str = "chat") -> None:
    with SessionLocal() as db:
        u = db.scalar(select(User).where(User.email == email))
        db.add_all([UsageRecord(user_id=u.id, kind=kind, provider="fake", model="m") for _ in range(n)])
        db.commit()


def test_plan_summary_and_ai_limit(user_client, fake_llm):
    s = user_client.get("/api/account/plan").json()
    assert s["plan"]["key"] == "free" and s["usage"]["ai_requests"] == 0 and s["limits_enabled"]
    assert {p["key"] for p in s["plans"]} == {"free", "pro", "team"}
    assert user_client.get("/api/auth/me").json()["plan"] == "free"

    conv = user_client.post("/api/conversations", json={"mode": "general"}).json()
    add_usage("alice@example.com", 50)
    r = user_client.post(f"/api/conversations/{conv['id']}/messages", json={"content": "hi"})
    assert r.status_code == 429 and "Free plan allows 50 AI requests" in r.json()["detail"]
    assert user_client.post("/api/agents/run", json={"content": "LMTD?"}).status_code == 429
    # non-AI usage (calculators) still works
    assert user_client.get("/api/calculators").status_code == 200

    set_user("alice@example.com", plan="pro")
    assert user_client.post(f"/api/conversations/{conv['id']}/messages", json={"content": "hi"}).status_code == 200
    set_user("alice@example.com", plan="team")
    add_usage("alice@example.com", 600)
    assert user_client.post(f"/api/conversations/{conv['id']}/messages", json={"content": "hi"}).status_code == 200


def test_upload_limit(user_client, monkeypatch):
    monkeypatch.setitem(plans.PLANS, "free", plans.Plan("free", "Free", 50, 1, 2, ""))
    assert upload(user_client, make_pdf(["Page one about gasification."])).status_code == 201
    r = upload(user_client, make_pdf(["Another page."]))
    assert r.status_code == 429 and "uploads" in r.json()["detail"]


def test_api_keys_lifecycle_and_scope(user_client):
    created = user_client.post("/api/account/api-keys", json={"name": "CI script"})
    assert created.status_code == 201
    key = created.json()["key"]
    assert key.startswith("ak_") and created.json()["prefix"] == key[:10]
    listed = user_client.get("/api/account/api-keys").json()
    assert len(listed) == 1 and "key" not in listed[0]

    api = TestClient(app, headers={"Authorization": f"Bearer {key}"})  # no cookie, no X-Requested-With
    assert api.get("/api/auth/me").json()["email"] == "alice@example.com"
    assert api.post("/api/projects", json={"name": "Via API"}).status_code == 201
    r = api.post("/api/calculators/lmtd/run", json={"inputs": {}})
    assert r.status_code in (200, 422)
    # a key cannot manage keys or reach admin
    assert api.post("/api/account/api-keys", json={"name": "escalate"}).status_code == 403
    assert api.get("/api/account/api-keys").status_code == 403
    assert api.get("/api/admin/overview").status_code == 403
    assert TestClient(app, headers={"Authorization": "Bearer ak_wrong"}).get("/api/auth/me").status_code == 401

    # plan limit on active keys (free: 2)
    assert user_client.post("/api/account/api-keys", json={"name": "two"}).status_code == 201
    assert user_client.post("/api/account/api-keys", json={"name": "three"}).status_code == 409

    # another user cannot revoke it; the owner can, and the key stops working
    other = make_client()
    register(other, "bob@example.com")
    kid = listed[0]["id"]
    assert other.delete(f"/api/account/api-keys/{kid}").status_code == 404
    assert user_client.delete(f"/api/account/api-keys/{kid}").status_code == 204
    assert api.get("/api/auth/me").status_code == 401
    assert user_client.delete(f"/api/account/api-keys/{uuid.uuid4()}").status_code == 404


def test_api_key_of_deactivated_user_is_rejected(user_client):
    key = user_client.post("/api/account/api-keys", json={"name": "k"}).json()["key"]
    set_user("alice@example.com", is_active=False)
    assert TestClient(app, headers={"Authorization": f"Bearer {key}"}).get("/api/auth/me").status_code == 401


@pytest.fixture
def admin_client(monkeypatch):
    monkeypatch.setenv("ADMIN_EMAILS", "Boss@Example.com")
    get_settings.cache_clear()
    c = make_client()
    register(c, "boss@example.com")
    yield c
    monkeypatch.delenv("ADMIN_EMAILS")
    get_settings.cache_clear()


def test_admin_dashboard(admin_client):
    users = make_client()
    register(users, "carol@example.com")
    add_usage("carol@example.com", 3, "agent")
    assert users.get("/api/admin/overview").status_code == 403
    assert users.get("/api/auth/me").json()["is_admin"] is False
    assert admin_client.get("/api/auth/me").json()["is_admin"] is True

    ov = admin_client.get("/api/admin/overview").json()
    assert ov["users"]["total"] == 2 and ov["users"]["by_plan"]["free"] == 2
    assert ov["ai_requests"] == 3 and ov["daily"][0]["kind"] == "agent" and ov["users"]["active_7d"] == 1

    lst = admin_client.get("/api/admin/users", params={"q": "carol"}).json()
    assert lst["total"] == 1 and lst["users"][0]["requests_30d"] == 3
    cid = lst["users"][0]["id"]
    assert admin_client.patch(f"/api/admin/users/{cid}", json={"plan": "pro"}).json()["plan"] == "pro"
    assert users.get("/api/account/plan").json()["plan"]["key"] == "pro"
    assert admin_client.patch(f"/api/admin/users/{cid}", json={"plan": "platinum"}).status_code == 422
    assert admin_client.patch(f"/api/admin/users/{cid}", json={"is_active": False}).status_code == 200
    assert users.get("/api/auth/me").status_code == 401

    me = admin_client.get("/api/auth/me").json()["id"]
    assert admin_client.patch(f"/api/admin/users/{me}", json={"is_active": False}).status_code == 400
    # admins are not limited
    add_usage("boss@example.com", 100)
    assert admin_client.get("/api/account/plan").json()["limits_enabled"] is False
