from fastapi.testclient import TestClient
from greencarbon.api.main import app
from greencarbon.seed import seed
from greencarbon import planner, store as s


def test_report(database, monkeypatch):
    monkeypatch.delenv("LLM_MODEL", raising=False)
    seed()
    client = TestClient(app)
    for question in planner.QUESTIONS:
        response = client.post(
            "/chat", json=dict(question=question, year=2026, project="niigata-demo")
        )
        assert response.status_code == 200 and response.json()["answer"]
        assert len(response.json()["tools"]) == 1 and response.json()["source"] == "rules"
    url = "/mrv/review?project=niigata-demo&year=2026"
    assert client.post(url, headers={"x-demo-user": "farmer-1"}).status_code == 403
    d = client.post(url).json()
    assert d["status"] == "pending" and "合成" in d["lines"][4]
    path = "/mrv/review/" + d["id"] + "/approved"
    assert client.post(path, headers={"x-demo-user": "farmer-1"}).status_code == 403
    assert client.post(path).json()["status"] == "approved"
    assert client.post(path).status_code == 409
    e = client.post(url + "&language=en").json()
    with s.transaction() as conn:
        s.log(
            conn,
            "aggregator",
            "evidence",
            "1",
            s.find(conn, s.reviews, e["id"])["season"],
            None,
            {"new": True},
        )
    assert client.post("/mrv/review/" + e["id"] + "/approved").status_code == 409


def test_private(monkeypatch):
    monkeypatch.setenv("LLM_MODEL", "model")
    monkeypatch.setenv("LLM_API_KEY", "gsk_synthetic")
    monkeypatch.setattr(planner.httpx, "Client", lambda **kw: 1 / 0)
    assert planner.plan("verified", False) == ("review", "rules")


def test_routes(monkeypatch):
    monkeypatch.delenv("LLM_MODEL", raising=False)
    assert planner.route("上位の圃場は？") == ("rank", "rules")
    assert planner.route("anything private") == (None, "rules")
    assert planner.route("今年の削減量は？") == ("total", "rules")
