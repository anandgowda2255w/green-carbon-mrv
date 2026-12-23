"""HTTP boundary. Every route runs as the signed-in actor (see greencarbon.auth)."""

import logging
import os
from datetime import date
from pathlib import Path
from typing import Literal
from zoneinfo import ZoneInfo
from datetime import datetime
from fastapi import (
    APIRouter,
    BackgroundTasks,
    Depends,
    Header,
    HTTPException,
    UploadFile,
    Response,
)
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field as Param
from PIL import UnidentifiedImageError
from .. import store as s
from ..auth import Actor, account_from_token, demo_enabled, is_aggregator, load_actor
from .. import draft, jobs, photos, satellite, weather, voice
from ..assistant.tools import explain_field
from ..methodology import METHODS, PENDING_MESSAGE
from ..models import ROOT, load_config, Field
from ..polygons import inclusion_problem
from ..workspace import Workspace, farmer_check, owned, snapshot

router = APIRouter(prefix="/mrv")


DEMO_USERS = {"aggregator", *(f"farmer-{i}" for i in range(1, 5))}
SIGN_IN = HTTPException(401, "Please sign in.", headers={"WWW-Authenticate": "Bearer"})


def current_actor(
    authorization: str | None = Header(None), x_demo_user: str | None = Header(None)
) -> Actor:
    """The signed-in account from a Bearer token, or a demo user when DEMO_AUTH=1."""
    scheme, _, token = (authorization or "").partition(" ")
    if scheme.lower() == "bearer" and token:
        ident = account_from_token(token)
        actor = load_actor(ident) if ident else None
        if not actor:
            raise SIGN_IN
        return actor
    if demo_enabled():
        user = x_demo_user or "aggregator"
        if user not in DEMO_USERS:
            raise HTTPException(403, "Choose a seeded demo user.")
        return Actor(user, "aggregator" if user == "aggregator" else "farmer")
    raise SIGN_IN


def aggregator(actor=Depends(current_actor)):
    if not is_aggregator(actor):
        raise HTTPException(403, "Aggregator role required.")
    return actor


def access(conn, sid, actor, lock=False):
    stmt = s.seasons.select().where(s.seasons.c.id == sid)
    row = conn.execute(stmt.with_for_update() if lock else stmt).mappings().first()
    if not row:
        raise HTTPException(404, "Season not found.")
    field = s.find(conn, s.fields, row["field_id"])
    if not is_aggregator(actor) and field["farmer"] != actor:
        raise HTTPException(403, "This field belongs to another farmer.")
    return row, field


@router.get("/projects")
def projects(actor=Depends(current_actor)):
    with s.transaction() as conn:
        records = conn.execute(s.projects.select()).mappings().all()
        return [
            dict(r)
            for r in records
            if is_aggregator(actor)
            or s.find(conn, s.farmers, actor)
            and s.find(conn, s.farmers, actor)["project"] == r["id"]
        ]


class MethodChoice(BaseModel):
    methodology: Literal["simplified_ipcc", "jcredit_nakaboshi"]


@router.post("/projects/{project}/methodology")
def set_methodology(project: str, body: MethodChoice, actor=Depends(aggregator)):
    if not METHODS[body.methodology].available:
        raise HTTPException(409, PENDING_MESSAGE)
    with s.transaction() as conn:
        row = s.find(conn, s.projects, project)
        if not row:
            raise HTTPException(404, "Project not found.")
        conn.execute(
            s.projects.update()
            .where(s.projects.c.id == project)
            .values(methodology=body.methodology)
        )
        s.log(
            conn,
            actor,
            "projects",
            project,
            None,
            {"methodology": row["methodology"]},
            {"methodology": body.methodology},
        )
    return {"methodology": body.methodology}


@router.get("/workspace", response_model=Workspace)
def workspace(
    project: str = "niigata-demo", year: int = 2026, actor=Depends(current_actor)
):
    with s.transaction() as conn:
        if not s.find(conn, s.projects, project):
            raise HTTPException(404, "Project not found. Run the seed command.")
        return snapshot(conn, project, year, actor)


@router.get("/season/{sid}")
def detail(sid: str, actor=Depends(current_actor)):
    with s.transaction() as conn:
        row, field = access(conn, sid, actor)
        decision = s.find(conn, s.checks, sid)
        decl = s.find(conn, s.declarations, sid)["payload"]
        items = [
            dict(id=r["id"], kind=r["kind"], **r["payload"])
            for r in conn.execute(
                s.evidence.select().where(s.evidence.c.season == sid)
            ).mappings()
        ]
        report = (
            explain_field(Field.model_validate(row["inputs"] | decl))
            if decl.get("drainage_end")
            else {}
        )
        check = decision["payload"] if decision else {}
        audit = history(conn, sid)
        if not is_aggregator(actor):
            check = farmer_check(check)
            items = [i for i in items if i["kind"] != "satellite"]
            audit = [a for a in audit if a["entity"] == "drainage_declarations"]
        return dict(
            inputs=row["inputs"],
            declaration=decl,
            check=check,
            formula=report.get("formula", []),
            evidence=items,
            audit=audit,
        )


def history(conn, sid):
    return [
        dict(r)
        for r in conn.execute(
            s.audit.select()
            .where(s.audit.c.season == sid)
            .order_by(s.audit.c.id.desc())
        ).mappings()
    ]


class Event(BaseModel):
    action: Literal["start", "end"]
    day: date


# A farmer can record the dates once and correct them once. Without a limit, trying
# dates until the satellite check passes would work.
FARMER_SUBMISSIONS = 2


def check_attempts(conn, sid, actor):
    if is_aggregator(actor):
        return
    completed = [
        r
        for r in history(conn, sid)
        if r["entity"] == "drainage_declarations"
        and r["actor"] == actor
        and (r["after"] or {}).get("drainage_end")
    ]
    if len(completed) >= FARMER_SUBMISSIONS:
        raise HTTPException(
            409, "These dates were already corrected once. Ask your coordinator to change them."
        )


def next_declaration(season, prev, event):
    """The declaration after this event, or an HTTP error if the event is not allowed."""
    day = str(event.day)
    if event.day > datetime.now(ZoneInfo("Asia/Tokyo")).date():
        raise HTTPException(422, "Record the date once it has happened.")
    if not season["inputs"]["season_start"] <= day <= season["inputs"]["season_end"]:
        raise HTTPException(422, "Choose a date inside the selected season.")
    decl = dict(prev)
    if event.action == "start":
        decl.update(drainage_start=day, drainage_end=None)
    elif not prev.get("drainage_start") or day < prev["drainage_start"]:
        raise HTTPException(422, "The end must follow the recorded start.")
    else:
        decl["drainage_end"] = day
    return decl


@router.post("/season/{sid}/declaration")
def declare(sid: str, event: Event, actor=Depends(current_actor)):
    # 1. Read and validate without holding locks.
    with s.reader() as conn:
        season, field = access(conn, sid, actor)
        prev = s.find(conn, s.declarations, sid)["payload"]
        if next_declaration(season, prev, event) == prev:
            return prev
        check_attempts(conn, sid, actor)
    # 2. Fetch satellite and weather data with no transaction open (uses the cache).
    scenes = satellite.scenes_for(field, season)
    rain = weather.rain_for(field, event.day)
    # 3. One short transaction writes the declaration and everything derived from it.
    with s.transaction() as conn:
        season, field = access(conn, sid, actor, True)
        prev = s.find(conn, s.declarations, sid)["payload"]
        decl = next_declaration(season, prev, event)
        if prev == decl:
            return decl
        check_attempts(conn, sid, actor)
        s.change(conn, s.declarations, sid, sid, decl, actor)
        old_check = s.find(conn, s.checks, sid)
        if old_check and old_check["payload"].get("included"):
            s.change(
                conn,
                s.checks,
                sid,
                sid,
                {k: v for k, v in old_check["payload"].items() if k != "included"},
                actor,
            )
        for r in conn.execute(
            s.evidence.select().where(
                s.evidence.c.season == sid, s.evidence.c.kind == "photo"
            )
        ).mappings():
            payload = r["payload"]
            assessment = photos.assess(
                payload.get("point"),
                payload.get("date"),
                field["geometry"],
                decl,
                load_config()["photo_buffer_m"]["value"],
            )
            s.change(
                conn,
                s.evidence,
                r["id"],
                sid,
                payload | dict(assessment=assessment),
                actor,
                kind="photo",
            )
        satellite.record(conn, sid, scenes, actor)
        weather.record(conn, sid, event.day, rain, actor)
        return decl


@router.post("/season/{sid}/photo")
def photo(sid: str, file: UploadFile, actor=Depends(current_actor)):
    with s.reader() as conn:
        access(conn, sid, actor)
    try:
        # Image work and the optional vision model run with no transaction open.
        prepared = photos.prepare(file.file.read(12 * 1024 * 1024 + 1))
    except (ValueError, UnidentifiedImageError, OSError):
        logging.exception("Photo could not be processed")
        raise HTTPException(
            422, "Choose a valid JPEG or PNG image within the size limit."
        )
    with s.transaction() as conn:
        access(conn, sid, actor, True)
        try:
            return photos.record(conn, sid, prepared, actor)
        except photos.PhotoReused as exc:
            raise HTTPException(409, str(exc))


@router.get("/thumbnail/{ident}")
def thumbnail(ident: str, actor=Depends(current_actor)):
    with s.transaction() as conn:
        item = s.find(conn, s.evidence, ident)
        if not item or item["kind"] != "photo":
            raise HTTPException(404, "Photo not found.")
        access(conn, item["season"], actor)
        return FileResponse(
            Path(os.getenv("PHOTO_DIR") or ROOT / "data/photos")
            / item["payload"]["thumbnail"]
        )


class Speech(BaseModel):
    text: str = Param(min_length=1, max_length=2000)
    project: str = "niigata-demo"
    year: int


@router.post("/voice", response_model=voice.Proposal)
def propose(body: Speech, actor=Depends(current_actor)):
    with s.transaction() as conn:
        fields = [r["field_id"] for r in owned(conn, body.project, body.year, actor)]
    try:
        return voice.extract(
            body.text, datetime.now(ZoneInfo("Asia/Tokyo")).date(), fields
        )
    except Exception:
        logging.exception("Voice extraction failed")
        raise HTTPException(
            422, "Could not read the declaration. Enter the date manually."
        )


class Job(BaseModel):
    id: str
    kind: str
    status: str
    total: int
    done: int
    failed: int
    errors: list[dict]


@router.post("/recheck")
def bulk(
    project: str, year: int, background: BackgroundTasks, actor=Depends(aggregator)
):
    """Start a background re-check. Poll GET /mrv/jobs/{id} for progress."""
    with s.reader() as conn:
        sids = [r["id"] for r in owned(conn, project, year, actor)]
    ident = jobs.create("recheck", len(sids))
    background.add_task(jobs.run_recheck, ident, sids, actor)
    return {"job": ident, "total": len(sids)}


@router.get("/jobs/{ident}", response_model=Job)
def job(ident: str, actor=Depends(aggregator)):
    row = jobs.get(ident)
    if not row:
        raise HTTPException(404, "Job not found.")
    return row


@router.post("/season/{sid}/include")
def include(sid: str, actor=Depends(aggregator)):
    with s.transaction() as conn:
        season, field = access(conn, sid, actor, True)
        project = s.find(conn, s.farmers, field["farmer"])["project"]
        plot = next(
            p
            for p in snapshot(conn, project, season["year"], actor).fields
            if p.sid == sid
        )
        if plot.status != "verified":
            raise HTTPException(409, "Only eligible, verified fields can be included.")
        if problem := inclusion_problem(conn, season, field):
            raise HTTPException(409, problem)
        old = s.find(conn, s.checks, sid)["payload"]
        s.change(conn, s.checks, sid, sid, old | {"included": True}, actor)
        return {"included": True}


class Acknowledge(BaseModel):
    id: str


@router.post("/acknowledge")
def acknowledge(body: Acknowledge, actor=Depends(current_actor)):
    with s.transaction() as conn:
        row = s.find(conn, s.alerts, body.id)
        if not row:
            raise HTTPException(404, "Alert not found.")
        access(conn, row["season"], actor, True)
        s.change(
            conn,
            s.alerts,
            body.id,
            row["season"],
            row["payload"] | {"status": "acknowledged"},
            actor,
        )
        return {"status": "acknowledged"}


@router.get("/draft/{kind}")
def report(
    kind: Literal["xlsx", "pdf"], project: str, year: int, actor=Depends(aggregator)
):
    ws = workspace(project, year, actor)
    fmt = (
        "application/pdf"
        if kind == "pdf"
        else "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    )
    return Response(
        draft.render(ws, project, year, kind),
        media_type=fmt,
        headers={
            "Content-Disposition": f'attachment; filename="monitoring-draft-{year}.{kind}"'
        },
    )


@router.get("/audit")
def audit_log(project: str, year: int, actor=Depends(aggregator)):
    with s.transaction() as conn:
        ids = [r["id"] for r in owned(conn, project, year, actor)]
        return [
            dict(r)
            for r in conn.execute(
                s.audit.select()
                .where(s.audit.c.season.in_(ids))
                .order_by(s.audit.c.id.desc())
            ).mappings()
        ]


@router.post("/review")
def prepare_review(
    project: str,
    year: int,
    language: Literal["ja", "en"] = "ja",
    actor=Depends(aggregator),
):
    from .. import review

    with s.reader() as conn:
        try:
            facts = review.facts(conn, project, year, actor)
        except (ValueError, TypeError):
            raise HTTPException(404, "No reportable fields")
    result = review.agent.invoke(dict(facts=facts, language=language))
    draft = dict(
        project=project,
        year=year,
        source=result["source"],
        revision=review.digest(facts),
        lines=result["lines"],
    )
    from uuid import uuid4

    ident = uuid4().hex
    with s.transaction() as conn:
        payload = dict(**draft, id=ident, status="pending", prepared_by=str(actor))
        s.change(conn, s.reviews, ident, facts["fields"][0]["sid"], payload, actor)
        return payload


@router.post("/review/{ident}/{decision}")
def decide_review(
    ident: str, decision: Literal["approved", "rejected"], actor=Depends(aggregator)
):
    from .. import review

    with s.transaction() as conn:
        row = (
            conn.execute(
                s.reviews.select().where(s.reviews.c.id == ident).with_for_update()
            )
            .mappings()
            .first()
        )
        if not row:
            raise HTTPException(404, "Unknown report")
        d = row["payload"]
        if d["status"] != "pending":
            raise HTTPException(409, "Decision already recorded")
        conn.execute(
            s.seasons.select()
            .where(s.seasons.c.year == d["year"])
            .order_by(s.seasons.c.id)
            .with_for_update()
        ).all()
        current = review.facts(conn, d["project"], d["year"], actor)
        if review.digest(current) != d["revision"]:
            raise HTTPException(409, "Data changed. Regenerate draft.")
        if decision == "approved":
            if not current["confirmed_fields"]:
                raise HTTPException(409, "No confirmed fields to report yet.")
            # The demo has a single aggregator, so only real accounts need a second person
            if d.get("prepared_by") == actor and not demo_enabled():
                raise HTTPException(403, "Another aggregator must approve this draft.")
        payload = dict(d, status=decision, reviewer=str(actor))
        s.change(conn, s.reviews, ident, row["season"], payload, actor)
        return payload
