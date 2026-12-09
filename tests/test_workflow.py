from datetime import date
from unittest.mock import Mock
from fastapi.testclient import TestClient
import pytest
from greencarbon.api.main import app
from greencarbon.seed import seed
from greencarbon.voice import extract


@pytest.mark.parametrize(
    "relative,day", [("昨日", "2026-06-19"), ("一昨日", "2026-06-18")]
)
def test_relative_extraction(relative, day):
    client = Mock()
    client.chat.return_value.message.content = (
        '{"field_id":"N-03","action":"start","day":"' + day + '"}'
    )
    assert (
        str(
            extract(
                relative + "から3番の田んぼで中干しを始めた",
                date(2026, 6, 20),
                ["N-03"],
                client,
            ).day
        )
        == day
    )
    assert day in client.chat.call_args.kwargs["messages"][0]["content"]


def test_roles_draft_and_declaration(database):
    seed()
    api = TestClient(app)
    own = {"x-demo-user": "farmer-1"}
    ws = api.get("/mrv/workspace").json()
    assert {f["status"] for f in ws["fields"]} == {
        "verified",
        "suspicious",
        "insufficient",
        "unconfirmed",
        "ineligible",
    }
    assert len(api.get("/mrv/workspace", headers=own).json()["fields"]) == 5
    assert api.get("/fields", headers=own).status_code == 403
    assert api.get("/mrv/season/N-02:2026", headers=own).status_code == 403
    assert api.post("/mrv/season/N-01:2026/include", headers=own).status_code == 403
    resp = api.post(
        "/mrv/season/N-01:2026/declaration",
        headers=own,
        json={"action": "start", "day": "2026-06-21"},
    )
    assert resp.json()["drainage_end"] is None
    details = api.get("/mrv/season/N-01:2026", headers=own).json()
    assert any(a["actor"] == "farmer-1" for a in details["audit"])
    assert "included" not in details["check"]
    for ext, magic in [("pdf", b"%PDF"), ("xlsx", b"PK")]:
        assert api.get(
            "/mrv/draft/" + ext + "?project=niigata-demo&year=2026"
        ).content.startswith(magic)


def test_recheck_job_reports_progress(database):
    seed()
    api = TestClient(app)
    started = api.post("/mrv/recheck?project=niigata-demo&year=2026").json()
    assert started["total"] == 20
    job = api.get("/mrv/jobs/" + started["job"]).json()
    assert (job["status"], job["done"], job["failed"]) == ("finished", 20, 0)
    assert api.get("/mrv/jobs/missing").status_code == 404
    farmer = {"x-demo-user": "farmer-1"}
    assert api.get("/mrv/jobs/" + started["job"], headers=farmer).status_code == 403


def test_failed_field_does_not_undo_the_others(database, monkeypatch):
    from greencarbon import satellite, store as s

    seed()
    fetch = satellite.scenes_for

    def flaky(field, season):
        if season["id"] == "N-02:2026":
            raise RuntimeError("STAC timeout")
        return fetch(field, season)

    monkeypatch.setattr(satellite, "scenes_for", flaky)
    api = TestClient(app)
    with s.transaction() as conn:
        conn.execute(s.checks.delete().where(s.checks.c.season.like("%:2026")))
    started = api.post("/mrv/recheck?project=niigata-demo&year=2026").json()
    job = api.get("/mrv/jobs/" + started["job"]).json()
    assert (job["done"], job["failed"]) == (19, 1)
    assert job["errors"] == [
        {"sid": "N-02:2026", "error": "RuntimeError: STAC timeout"}
    ]
    with s.reader() as conn:
        assert s.find(conn, s.checks, "N-01:2026")
        assert not s.find(conn, s.checks, "N-02:2026")
