"""Read models used by the web client and monitoring draft."""

from datetime import date
from pydantic import BaseModel
from . import store as s
from .auth import is_aggregator
from .methodology import estimate
from .models import Field, load_config
from .weather import advice


class Estimate(BaseModel):
    reduction_tco2e: float
    low_tco2e: float
    high_tco2e: float


class Plot(BaseModel):
    id: str
    sid: str
    farmer: str
    area: float
    lat: float
    lon: float
    geometry: dict
    approximate: bool
    synthetic: bool
    status: str
    stage: str
    reason: str
    orbit: str | None
    start: str | None
    end: str | None
    estimate: Estimate | None
    evidence_count: int
    evidence_summary: dict[str, int]
    advice: str | None
    days_drained: int
    as_of: str


class Alert(BaseModel):
    id: str
    sid: str
    severity: str
    ja: str
    en: str
    status: str


class Workspace(BaseModel):
    fields: list[Plot]
    alerts: list[Alert]
    total: Estimate
    monthly: dict[str, float]
    methodology: str
    methodology_pending: bool
    version: str
    varying_factors: list[str]


def owned(conn, project, year, actor):
    joined = s.seasons.join(s.fields, s.fields.c.id == s.seasons.c.field_id).join(
        s.farmers, s.farmers.c.id == s.fields.c.farmer
    )
    stmt = (
        s.seasons.select()
        .select_from(joined)
        .where(s.farmers.c.project == project, s.seasons.c.year == year)
    )
    if not is_aggregator(actor):
        stmt = stmt.where(s.fields.c.farmer == actor)
    return conn.execute(stmt.order_by(s.seasons.c.field_id)).mappings().all()


def snapshot(conn, project, year, actor):
    cfg = load_config()
    seasons = owned(conn, project, year, actor)
    records, plots, alerts = [], [], []
    for season in seasons:
        sid = season["id"]
        field = s.find(conn, s.fields, season["field_id"])
        decl = s.find(conn, s.declarations, sid)["payload"]
        start, end = decl.get("drainage_start"), decl.get("drainage_end")
        if start and end:
            records.append(Field.model_validate(season["inputs"] | decl))
        check = s.find(conn, s.checks, sid)
        decision = check["payload"] if check else {}
        alerts.extend(
            Alert(id=r["id"], sid=sid, **r["payload"])
            for r in conn.execute(
                s.alerts.select().where(s.alerts.c.season == sid)
            ).mappings()
            if r["payload"].get("active")
        )
        evidence_summary = dict(
            conn.execute(
                s.sa.select(s.evidence.c.kind, s.sa.func.count())
                .where(s.evidence.c.season == sid)
                .group_by(s.evidence.c.kind)
            ).all()
        )
        as_of = date(season["year"], 6, 17) if field["synthetic"] else date.today()
        guidance = advice(decl, season["inputs"], [], as_of, cfg)
        plots.append(
            dict(
                id=field["id"],
                sid=sid,
                farmer=field["farmer"],
                area=season["inputs"]["area_ha"],
                geometry=field["geometry"],
                lat=field["lat"],
                lon=field["lon"],
                approximate=field["approximate"],
                synthetic=field["synthetic"],
                start=start,
                end=end,
                status=decision.get("status", "insufficient"),
                reason=decision.get("reason", "No satellite check"),
                orbit=decision.get("orbit"),
                stage=(
                    "included"
                    if decision.get("included")
                    else decision.get("status", "declared")
                ),
                evidence_count=sum(evidence_summary.values()),
                evidence_summary=evidence_summary,
                days_drained=guidance["days"],
                as_of=str(as_of),
                advice=guidance["eligible_date"],
            )
        )
    result = estimate(s.find(conn, s.projects, project), records, cfg)
    by_id = {r["field_id"]: r for r in result["fields"]}
    for plot in plots:
        row = by_id.get(plot["id"])
        plot["estimate"] = row
        if row and not row["eligible"]:
            plot.update(status="ineligible", stage="ineligible")
        elif plot["stage"] == "insufficient":
            plot["stage"] = "collected" if plot["evidence_count"] else "declared"
    return Workspace(
        fields=plots,
        alerts=alerts,
        **{
            k: result[k]
            for k in (
                "total",
                "monthly",
                "methodology",
                "methodology_pending",
                "version",
                "varying_factors",
            )
        }
    )
