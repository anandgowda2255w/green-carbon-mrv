from io import BytesIO

from fastapi.testclient import TestClient
from openpyxl import load_workbook
from pypdf import PdfReader
import pytest

from greencarbon.api.main import app
from greencarbon.models import ROOT


@pytest.fixture
def api(database):
    client = TestClient(app)
    data = (ROOT / "data/sample_fields.csv").read_bytes()
    assert client.post("/fields", files={"file": data}).json() == {
        "saved": 15,
        "errors": [],
    }
    return client


def test_sample_api(api):
    fields = api.get("/fields").json()
    result = api.get("/results?year=2025").json()
    assert len(fields) == len(result["fields"]) == 15
    assert sum(result["monthly"].values()) == pytest.approx(
        result["total"]["reduction_tco2e"]
    )
    assert api.get("/results/SYN-01?year=2025").json() == result["fields"][0]
    assert api.get("/results/missing").status_code == 404
    assert api.get("/results?year=1999").json()["fields"] == []


def test_exports(api):
    book = load_workbook(BytesIO(api.get("/report.xlsx?year=2025").content))
    assert book.sheetnames == ["Inputs", "Results", "Monthly", "Constants"]
    assert book["Inputs"].max_row == 16
    assert "source" in [c.value for c in book["Constants"][1]]
    target = api.get("/results?year=2025").json()["total"]["reduction_tco2e"]
    assert sum(r[-1] for r in list(book["Monthly"].values)[1:]) == pytest.approx(target)
    pdf = PdfReader(BytesIO(api.get("/report.pdf?year=2025").content))
    assert len(pdf.pages) == 2
    assert "水田メタン" in pdf.pages[0].extract_text()
    assert "SYN-15" in pdf.pages[1].extract_text()


def test_chat_without_documents(api, monkeypatch, tmp_path):
    from greencarbon.assistant import agent, rag

    monkeypatch.setitem(
        agent.FUNCTIONS,
        "search_documents",
        lambda query: rag.retrieve(query, docs=tmp_path),
    )
    from unittest.mock import Mock
    from types import SimpleNamespace as Obj

    client = Mock()
    client.chat.return_value.message.tool_calls = [
        Obj(function=Obj(name="search_documents", arguments={"query": "要件"}))
    ]
    monkeypatch.setattr(agent.local_ai, "client", lambda: client)
    reply = api.post("/chat", json={"question": "中干し延長の要件は?", "year": 2025})
    assert reply.json()["answer"] == "not found in the documents"
