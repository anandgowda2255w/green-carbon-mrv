"""Evidence-bound drafts. Only an aggregator can decide on a stored revision."""

import hashlib, json
from typing import TypedDict
from langgraph.graph import START, END, StateGraph
from . import store as s, planner
from .workspace import snapshot
from .assistant.rag import search_documents
from .models import load_config
from .auth import demo_enabled


class State(TypedDict, total=False):
    facts: dict
    language: str
    action: str
    source: str
    reference: str
    lines: list[str]


def facts(conn, project, year, actor):
    w = snapshot(conn, project, year, actor)
    fields = sorted(w.fields, key=lambda f: f.sid)
    if not fields:
        raise ValueError("No fields")
    ids = [f.sid for f in fields]
    rows = (
        conn.execute(
            s.evidence.select()
            .where(s.evidence.c.season.in_(ids))
            .order_by(s.evidence.c.id)
        )
        .mappings()
        .all()
    )
    scenes = {i: [] for i in ids}
    for row in rows:
        if row["kind"] == "satellite":
            scenes[row["season"]].append(row["payload"]["scene"])
    revision = conn.execute(
        s.sa.select(s.sa.func.max(s.audit.c.id)).where(
            s.audit.c.season.in_(ids), s.audit.c.entity != "report_reviews"
        )
    ).scalar()
    return dict(
        project=project,
        year=year,
        revision=revision,
        method=w.methodology,
        version=w.version,
        total=None if w.methodology_pending else w.confirmed.reduction_tco2e,
        declared=None if w.methodology_pending else w.total.reduction_tco2e,
        confirmed_fields=w.confirmed_fields,
        fields=[
            dict(
                id=f.id,
                sid=f.sid,
                status=f.status,
                stage=f.stage,
                start=f.start,
                end=f.end,
                synthetic=f.synthetic,
                scenes=scenes[f.sid],
            )
            for f in fields
        ],
        config=load_config(),
    )


def digest(data):
    return hashlib.sha256(
        json.dumps(data, sort_keys=True, ensure_ascii=False).encode()
    ).hexdigest()


def decide(state):
    f = state["facts"]
    rows = f["fields"]
    status = next(
        (
            k
            for k in [
                "suspicious",
                "insufficient",
                "unconfirmed",
                "ineligible",
                "verified",
            ]
            if any(r["status"] == k for r in rows)
        ),
        "unknown",
    )
    action, source = planner.plan(
        status,
        demo_enabled()
        and f["project"] == "niigata-demo"
        and all(r["synthetic"] for r in rows),
    )
    return dict(action=action, source=source)


def retrieve(state):
    try:
        hits = search_documents("中干し モニタリング 証拠 monitoring evidence")[
            "chunks"
        ]
    except Exception:
        hits = []
    return dict(
        reference=" ".join(
            f"[{h['file']} p.{h['page']}] {h['text'][:140]}" for h in hits[:1]
        )
    )


def compose(state):
    f = state["facts"]
    ja = state["language"] == "ja"

    def L(a, b):
        return a if ja else b

    advice = {
        "compare": L(
            "申告と観測の矛盾を確認",
            "Compare conflicting declarations and observations",
        ),
        "collect": L("追加観測を収集", "Collect missing observations"),
        "dates": L("日付を確認", "Check dates"),
        "review": L("証拠を確認", "Review evidence"),
        "exclude": L("対象外の条件を確認", "Review exclusions"),
    }
    lines = [
        L(
            "草案・公式なJ-クレジット判定ではありません",
            "Draft only · no official J-Credit determination",
        ),
        f"{f['project']} / {f['year']} · {f['method']} {f['version']}",
        L("次の確認事項", "Next review") + " · " + advice[state["action"]],
        L("教育用推計（確認済み圃場）", "Educational estimate (confirmed fields)")
        + " · "
        + (f"{f['total']:.4f} t CO₂e" if f["total"] is not None else "—")
        + f" · {f['confirmed_fields']}/{len(f['fields'])} "
        + L("圃場", "fields")
        + " · "
        + L("未確認を含む申告合計", "all declared, not confirmed")
        + " "
        + (f"{f['declared']:.4f} t" if f["declared"] is not None else "—")
        + " [config/constants.yaml · workspace.confirmed]",
    ]
    for r in f["fields"]:
        tag = L("合成", "synthetic") if r["synthetic"] else L("登録", "registered")
        lines.append(
            f"[{r['sid']}] {tag} · {r['status']} / {r['stage']} · {r['start'] or '—'} → {r['end'] or '—'} · "
            + (", ".join(r["scenes"]) or L("観測なし", "no scenes"))
        )
    lines.append(
        state["reference"]
        or L(
            "方法論のPDF引用なし。要確認。",
            "No methodology passage retrieved. Manual review required.",
        )
    )
    return dict(lines=lines)


def verify(state):
    if (
        state["lines"] != compose(state)["lines"]
        or state["action"] not in planner.ACTIONS.values()
    ):
        raise ValueError("Invalid evidence")
    return {"lines": state["lines"]}


graph = StateGraph(State)
last = START
for fn in [retrieve, decide, compose, verify]:
    graph.add_node(fn.__name__, fn)
    graph.add_edge(last, fn.__name__)
    last = fn.__name__
graph.add_edge(last, END)
agent = graph.compile()
