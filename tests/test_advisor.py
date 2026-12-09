import threading
from datetime import date
from unittest.mock import Mock

import pytest
import requests
from fastapi.testclient import TestClient

from greencarbon import scheduler, store as s, weather
from greencarbon.api.main import app
from greencarbon.seed import seed

DAY = date(2026, 6, 17)


def test_schedule_is_daily_0600_tokyo_and_can_be_switched_off(monkeypatch):
    monkeypatch.setenv("ADVISOR_SCHEDULE", "1")
    with TestClient(app):
        job = app.state.scheduler.get_job("daily-advisor")
        fields = {f.name: str(f) for f in job.trigger.fields}
        assert (fields["hour"], fields["minute"]) == ("6", "0")
        assert str(job.trigger.timezone) == "Asia/Tokyo"
    monkeypatch.setenv("ADVISOR_SCHEDULE", "0")
    with TestClient(app):
        assert app.state.scheduler is None


def test_runs_once_per_day(database):
    seed()
    assert scheduler.run_advisor(DAY) == "ran"
    assert scheduler.run_advisor(DAY) == "skipped"  # a second worker on the same day


def test_lock_lets_only_one_concurrent_worker_run(database):
    seed()
    with scheduler.single_runner() as first:
        assert first
        result = []
        other = threading.Thread(target=lambda: result.append(scheduler.run_advisor(DAY)))
        other.start()
        other.join()
        assert result == ["skipped"]


def test_advisor_failure_never_raises(database, monkeypatch):
    seed()
    monkeypatch.setattr(weather, "run_daily", Mock(side_effect=RuntimeError("boom")))
    assert scheduler.run_advisor(DAY) == "failed"


@pytest.mark.parametrize(
    "url,allowed",
    [
        ("https://hooks.example.com/abc", True),
        ("http://hooks.example.com/abc", False),  # https only
        ("https://evil.example.net/abc", False),  # not listed
        ("http://localhost:9000/relay", True),
        ("http://127.0.0.1:9000/relay", True),
    ],
)
def test_webhook_allowlist(monkeypatch, url, allowed):
    monkeypatch.setenv("ADVISOR_WEBHOOK_ALLOWLIST", "hooks.example.com, other.example.org")
    assert weather.webhook_allowed(url) is allowed


def deliveries():
    with s.reader() as conn:
        return [
            r["after"]
            for r in conn.execute(s.audit.select().where(s.audit.c.entity == "webhook")).mappings()
        ]


def test_webhook_retries_once_then_logs_and_audits(database, monkeypatch):
    monkeypatch.setenv("ADVISOR_WEBHOOK_URL", "https://hooks.example.com/secret-token")
    monkeypatch.setenv("ADVISOR_WEBHOOK_ALLOWLIST", "hooks.example.com")
    post = Mock(side_effect=requests.ConnectionError("down"))
    monkeypatch.setattr(weather.requests, "post", post)
    outcome = weather.notify([{"en": "alert"}])
    assert post.call_count == 2 and post.call_args.kwargs["timeout"] == 10
    assert outcome["status"] == "failed"
    [audit] = deliveries()
    assert audit["target"] == "https://hooks.example.com"  # the secret path is not stored
    assert audit["attempts"] == 2


def test_webhook_success_and_rejection_are_audited(database, monkeypatch):
    monkeypatch.setenv("ADVISOR_WEBHOOK_URL", "http://localhost:9000/relay")
    post = Mock()
    monkeypatch.setattr(weather.requests, "post", post)
    assert weather.notify([{"en": "alert"}])["status"] == "delivered"
    monkeypatch.setenv("ADVISOR_WEBHOOK_URL", "https://not-listed.example.com/x")
    assert weather.notify([{"en": "alert"}])["status"] == "rejected"
    assert post.call_count == 1
    assert [d["status"] for d in deliveries()] == ["delivered", "rejected"]
