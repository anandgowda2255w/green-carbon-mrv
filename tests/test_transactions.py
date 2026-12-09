"""Network calls (satellite, weather, vision) must happen with no database transaction open."""

import io
from contextlib import contextmanager
from datetime import date

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from greencarbon import photos, satellite, seed as seeding, store as s, weather
from greencarbon.api.main import app


@pytest.fixture
def guard(monkeypatch):
    """Count open write transactions and fail any fetch made while one is open."""
    state = dict(open=0, fetches=0)
    real = s.transaction

    @contextmanager
    def counted(path=None):
        with real(path) as conn:
            state["open"] += 1
            try:
                yield conn
            finally:
                state["open"] -= 1

    def outside(fn):
        def wrapper(*args, **kwargs):
            assert state["open"] == 0, fn.__name__ + " called inside a transaction"
            state["fetches"] += 1
            return fn(*args, **kwargs)

        return wrapper

    monkeypatch.setattr(s, "transaction", counted)
    for module, name in [
        (satellite, "scenes_for"),
        (satellite, "synthetic_scenes"),
        (weather, "rain_for"),
        (weather, "daily"),
        (photos, "vision"),
    ]:
        monkeypatch.setattr(module, name, outside(getattr(module, name)))
    return state


def test_seed_fetches_outside_transactions(database, guard):
    seeding.seed()
    assert guard["fetches"] >= 80


def test_api_writes_fetch_outside_transactions(database, guard):
    seeding.seed()
    api = TestClient(app)
    guard["fetches"] = 0
    resp = api.post(
        "/mrv/season/N-01:2026/declaration",
        headers={"x-demo-user": "farmer-1"},
        json={"action": "end", "day": "2026-07-05"},
    )
    assert resp.status_code == 200 and guard["fetches"] >= 2
    buf = io.BytesIO()
    Image.new("RGB", (20, 20)).save(buf, "PNG")
    resp = api.post(
        "/mrv/season/N-01:2026/photo",
        headers={"x-demo-user": "farmer-1"},
        files={"file": ("p.png", buf.getvalue())},
    )
    assert resp.status_code == 200
    assert api.post("/mrv/recheck?project=niigata-demo&year=2026").status_code == 200


def test_daily_advisor_fetches_outside_transactions(database, guard):
    seeding.seed()
    job = weather.run_daily(date(2026, 6, 17))
    assert guard["fetches"] >= 20
    from greencarbon import jobs

    assert jobs.get(job)["done"] == 20
