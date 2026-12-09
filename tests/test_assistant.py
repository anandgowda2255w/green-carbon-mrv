from types import SimpleNamespace as Obj
from unittest.mock import Mock

import pytest
from reportlab.pdfgen.canvas import Canvas

from greencarbon.assistant import agent, rag, tools
from greencarbon.db import import_csv
from greencarbon.models import ROOT


def test_tools(tmp_path, monkeypatch, config):
    monkeypatch.setenv("MRV_TEST_SQLITE", str(tmp_path / "demo.db"))
    import_csv((ROOT / "data/sample_fields.csv").read_bytes(), config)
    records = tools.list_fields()
    assert len(records) == 15
    field = tools.get_field_result("SYN-04", 2025)
    assert field["area_ha"] == 1.69
    ranked = tools.rank_fields(2025, 2)
    assert [r["field_id"] for r in ranked] == ["SYN-15", "SYN-14"]
    monthly = tools.get_monthly_reduction(2025)
    assert monthly.keys() == {"2025-06", "2025-07"}
    assert tools.get_monthly_reduction(2025, "SYN-04") == field["monthly"]
    assert sum(monthly.values()) == pytest.approx(
        tools.get_total_reduction(2025)["reduction_tco2e"]
    )
    explanation = tools.explain_calculation("SYN-04", 2025)
    assert str(field["area_ha"]) in explanation["formula"][2]
    assert tools.get_field_result("absent", 2025)["error"]
    assert tools.get_total_reduction(1999)["error"]


def test_chunks():
    reader = Obj(
        pages=[
            Obj(extract_text=lambda: "稲作水田中干し延長"),
            Obj(extract_text=lambda: "二枚目"),
        ]
    )
    assert [(c["page"], c["text"]) for c in rag.chunks(reader, "sample.pdf", 5, 1)] == [
        (1, "稲作水田中"),
        (1, "中干し延長"),
        (2, "二枚目"),
    ]


def test_retrieval(tmp_path):
    doc = tmp_path / "synthetic.pdf"
    c = Canvas(str(doc))
    for phrase in ["Synthetic machinery manual", "Synthetic drainage requirement"]:
        c.drawString(30, 700, phrase)
        c.showPage()
    c.save()

    def embed(texts):
        return [[1, 0] if "drainage" in t else [0, 1] for t in texts]

    encoder = Mock(side_effect=embed)
    args = dict(docs=tmp_path, cache=tmp_path / "vectors.db", embedder=encoder)
    hit = rag.retrieve("drainage?", **args)["chunks"][0]
    assert (hit["file"], hit["page"]) == (doc.name, 2)
    encoder.reset_mock()
    assert rag.retrieve("drainage?", **args)["chunks"][0] == hit
    encoder.assert_called_once_with(["drainage?"])
    doc.unlink()
    assert not rag.retrieve("drainage?", **args)["chunks"]


def message(content="", name=None, args=None):
    calls = [Obj(function=Obj(name=name, arguments=args or {}))] if name else []
    return Obj(message=Obj(content=content, tool_calls=calls))


@pytest.mark.parametrize(
    "reply,expected",
    [
        ("Total 2.45", "Total 2.45"),
        ("Total 999", "Total 2.45 t CO2e"),
        ("Local model metadata</think>\nTotal 2.45", "Total 2.45"),
    ],
)
def test_tool_loop(monkeypatch, reply, expected):
    monkeypatch.setitem(
        agent.FUNCTIONS, "get_total_reduction", lambda year: {"total": 2.45}
    )
    client = Mock()
    client.chat.side_effect = [
        message(name="get_total_reduction", args={"year": 2025}),
        message(reply),
    ]
    assert agent.answer("total?", 2025, client) == expected


def test_rule_routing(monkeypatch):
    search = Mock(
        return_value={
            "chunks": [{"file": "synthetic.pdf", "page": 2, "text": "架空の例"}]
        }
    )
    monkeypatch.setitem(agent.FUNCTIONS, "search_documents", search)
    client = Mock()
    client.chat.side_effect = [
        message(name="search_documents", args={"query": "要件"}),
        message("unsupported claim"),
    ]
    assert (
        agent.answer("中干し延長の要件は?", client=client)
        == "架空の例 [synthetic.pdf, p. 2]"
    )
    search.return_value = {"chunks": [], "status": "ok"}
    client = Mock()
    client.chat.return_value = message(
        name="search_documents", args={"query": "policy"}
    )
    assert (
        agent.answer("What does the manual say?", client=client)
        == "not found in the documents"
    )


def total_tool(monkeypatch, value=11.8932408):
    monkeypatch.setitem(
        agent.FUNCTIONS, "get_total_reduction", lambda year: {"total": value}
    )


@pytest.mark.parametrize(
    "reply",
    [
        "Total 11.893 t CO2e",  # rounded to 3 decimals
        "Total 11.89 t CO2e",
        "Total 11.9 t CO2e",
        "Total 12 t CO2e",
        "Total 11.8932408 t CO2e",
        "In 2025 the total was 11.893",  # year from the question
    ],
)
def test_rounded_numbers_pass(monkeypatch, reply):
    total_tool(monkeypatch)
    client = Mock()
    client.chat.side_effect = [
        message(name="get_total_reduction", args={"year": 2025}),
        message(reply),
    ]
    assert agent.answer("total for 2025?", 2025, client) == reply


@pytest.mark.parametrize("reply", ["Total 12.5 t CO2e", "Total 11.894 t CO2e", "About 7 fields"])
def test_invented_number_fails(monkeypatch, reply):
    total_tool(monkeypatch)
    client = Mock()
    client.chat.side_effect = [
        message(name="get_total_reduction", args={"year": 2025}),
        message(reply),
    ]
    assert agent.answer("total?", 2025, client) == "Total 11.8932408 t CO2e"


def test_rank_positions_allowed(monkeypatch):
    monkeypatch.setitem(
        agent.FUNCTIONS,
        "rank_fields",
        lambda year, top_n: [
            {"field_id": "A", "year": 2025, "reduction_tco2e": 0.51},
            {"field_id": "B", "year": 2025, "reduction_tco2e": 0.42},
        ],
    )
    client = Mock()
    client.chat.side_effect = [
        message(name="rank_fields", args={"year": 2025, "top_n": 2}),
        message("1. A 0.51\n2. B 0.42"),
    ]
    assert agent.answer("top fields?", 2025, client) == "1. A 0.51\n2. B 0.42"


def test_invalid_arguments_are_sent_back_for_a_retry(monkeypatch):
    def get_total_reduction(year: int):
        return {"total": 2.45}

    monkeypatch.setitem(agent.FUNCTIONS, "get_total_reduction", get_total_reduction)
    client = Mock()
    client.chat.side_effect = [
        message(name="get_total_reduction", args={"year": "last year"}),
        message(name="get_total_reduction", args={"year": "2025"}),  # coerced to int
        message("Total 2.45"),
    ]
    assert agent.answer("total?", 2025, client) == "Total 2.45"
    sent = client.chat.call_args_list[1].kwargs["messages"]  # shared list
    assert {
        "role": "tool",
        "tool_name": "get_total_reduction",
        "content": "Invalid arguments: year, retry",
    } in sent


def test_missing_and_unknown_arguments_are_named(monkeypatch):
    def get_field_result(field_id: str, year: int):
        return {"error": "unused"}

    monkeypatch.setitem(agent.FUNCTIONS, "get_field_result", get_field_result)
    clean, bad = agent.checked_arguments(get_field_result, {"field": "N-01", "year": 2025})
    assert clean == {"year": 2025} and bad == ["field", "field_id"]


@pytest.mark.parametrize(
    "error",
    [
        ConnectionError("refused"),
        __import__("httpx").ConnectError("refused"),
        __import__("ollama").ResponseError("model not found"),
    ],
)
def test_connection_and_ollama_errors_mean_unavailable(error):
    client = Mock()
    client.chat.side_effect = error
    assert agent.answer("total?", 2025, client) == "The local AI model is unavailable."
    assert agent.answer("合計は?", 2025, client) == "ローカルAIを利用できません。"


def test_other_failures_are_logged_and_neutral(monkeypatch, caplog):
    def broken(year: int):
        raise KeyError("reduction_tco2e")

    monkeypatch.setitem(agent.FUNCTIONS, "get_total_reduction", broken)
    client = Mock()
    client.chat.return_value = message(name="get_total_reduction", args={"year": 2025})
    assert agent.answer("total?", 2025, client) == "Could not answer this question."
    assert "Assistant failed to answer" in caplog.text
