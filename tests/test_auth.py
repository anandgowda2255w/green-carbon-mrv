"""Sign-in: tokens, roles read from the database, lockout, and demo mode switched off."""

from datetime import datetime, timedelta, timezone

import jwt
import pytest
from fastapi.testclient import TestClient

from greencarbon import auth
from greencarbon import store as s
from greencarbon.api.main import app
from greencarbon.seed import seed

PASSWORD = "correct horse battery"


@pytest.fixture
def api(database, monkeypatch):
    """Seeded data, real sign-in (no demo mode), one aggregator and one farmer account."""
    monkeypatch.delenv("DEMO_AUTH", raising=False)
    monkeypatch.setenv("AUTH_SECRET", "x" * 40)
    auth._failures.clear()
    seed()
    with s.transaction() as conn:
        auth.add_user(conn, "alice", "aggregator", PASSWORD)
        auth.add_user(conn, "farmer-1", "farmer", PASSWORD)
    return TestClient(app)


def sign_in(api, user):
    reply = api.post("/auth/login", json={"username": user, "password": PASSWORD})
    assert reply.status_code == 200
    return {"Authorization": "Bearer " + reply.json()["token"]}


def test_every_route_needs_sign_in(api):
    for path in ("/mrv/workspace", "/mrv/projects", "/fields", "/mrv/audit?project=niigata-demo&year=2026"):
        assert api.get(path).status_code == 401
    assert api.post("/chat", json={"question": "total?"}).status_code == 401
    # The demo header means nothing once demo mode is off.
    assert api.get("/mrv/workspace", headers={"x-demo-user": "aggregator"}).status_code == 401
    assert api.get("/auth/config").json() == {"demo": False}


def test_sign_in_and_roles(api):
    boss, farmer = sign_in(api, "alice"), sign_in(api, "farmer-1")
    assert api.get("/auth/me", headers=boss).json() == {"actor": "alice", "role": "aggregator"}
    assert len(api.get("/mrv/workspace", headers=boss).json()["fields"]) == 20
    assert api.get("/fields", headers=boss).status_code == 200
    # A farmer sees only their own five fields and no aggregator pages.
    assert len(api.get("/mrv/workspace", headers=farmer).json()["fields"]) == 5
    assert api.get("/fields", headers=farmer).status_code == 403
    assert api.get("/mrv/audit?project=niigata-demo&year=2026", headers=farmer).status_code == 403
    assert api.get("/mrv/season/N-02:2026", headers=farmer).status_code == 403


def test_audit_records_the_signed_in_user(api):
    farmer = sign_in(api, "farmer-1")
    reply = api.post(
        "/mrv/season/N-01:2026/declaration",
        headers=farmer,
        json={"action": "start", "day": "2026-06-21"},
    )
    assert reply.status_code == 200
    audit = api.get("/mrv/season/N-01:2026", headers=farmer).json()["audit"]
    assert any(a["actor"] == "farmer-1" and a["entity"] == "drainage_declarations" for a in audit)


def test_bad_tokens_are_refused(api):
    expired = jwt.encode(
        {"sub": "alice", "exp": datetime.now(timezone.utc) - timedelta(minutes=1)},
        "x" * 40,
        algorithm="HS256",
    )
    forged = jwt.encode({"sub": "alice"}, "y" * 40, algorithm="HS256")
    for token in (expired, forged, "not-a-token"):
        headers = {"Authorization": "Bearer " + token}
        assert api.get("/mrv/workspace", headers=headers).status_code == 401


def test_removed_account_loses_access_at_once(api):
    boss = sign_in(api, "alice")
    with s.transaction() as conn:
        conn.execute(s.users.delete().where(s.users.c.id == "alice"))
    assert api.get("/mrv/workspace", headers=boss).status_code == 401


def test_wrong_passwords_lock_the_account(api):
    for _ in range(auth.MAX_FAILURES):
        reply = api.post("/auth/login", json={"username": "alice", "password": "wrong password"})
        assert reply.status_code == 401
    # Even the right password is refused while locked, with the same message.
    reply = api.post("/auth/login", json={"username": "alice", "password": PASSWORD})
    assert reply.status_code == 401
    assert reply.json()["detail"] == "Wrong username or password, or too many attempts."


def test_passwords_are_stored_hashed(api):
    with s.reader() as conn:
        stored = s.find(conn, s.users, "alice")["password_hash"]
    assert PASSWORD not in stored and stored.startswith("$2")


def test_account_rules(api):
    with s.transaction() as conn:
        with pytest.raises(ValueError):
            auth.add_user(conn, "farmer-99", "farmer", PASSWORD)  # no such farmer
        with pytest.raises(ValueError):
            auth.add_user(conn, "bob", "aggregator", "short")
        with pytest.raises(ValueError):
            auth.add_user(conn, "bob", "admin", PASSWORD)


def test_short_secret_is_rejected(monkeypatch):
    monkeypatch.setenv("AUTH_SECRET", "too-short")
    with pytest.raises(RuntimeError):
        auth.issue_token("alice")
