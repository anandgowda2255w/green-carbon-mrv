import csv
import os

import pytest

from greencarbon import store as s
from greencarbon.models import ROOT, load_config


@pytest.fixture
def config():
    return load_config()


@pytest.fixture
def row():
    with (ROOT / "data/sample_fields.csv").open(encoding="utf-8") as source:
        return next(csv.DictReader(source))


@pytest.fixture(autouse=True)
def no_scheduler(monkeypatch):
    """Tests never start the 06:00 advisor unless they ask for it."""
    monkeypatch.setenv("ADVISOR_SCHEDULE", "0")


@pytest.fixture(autouse=True)
def demo_sign_in(monkeypatch):
    """Most tests act as demo users (X-Demo-User). Sign-in tests turn this off."""
    monkeypatch.setenv("DEMO_AUTH", "1")


@pytest.fixture(
    params=["sqlite", pytest.param("postgres", marks=pytest.mark.postgres)]
)
def database(request, tmp_path, monkeypatch):
    """Run a test on temporary SQLite, and on PostgreSQL when DATABASE_URL is set.

    The PostgreSQL run drops and recreates all tables, so it only accepts a
    database whose name contains "test".
    """
    if request.param == "sqlite":
        monkeypatch.setenv("MRV_TEST_SQLITE", str(tmp_path / "test.db"))
        return "sqlite"
    url = os.getenv("DATABASE_URL")
    if not url:
        pytest.skip("DATABASE_URL is not set")
    if "test" not in url.rsplit("/", 1)[-1]:
        pytest.skip("Use an expendable database whose name contains 'test'")
    monkeypatch.delenv("MRV_TEST_SQLITE", raising=False)
    engine = s.engine(s.location())
    s.meta.drop_all(engine)
    s.meta.create_all(engine)
    return "postgres"
