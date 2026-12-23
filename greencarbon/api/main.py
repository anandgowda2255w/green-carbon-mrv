from fastapi import APIRouter, Depends, FastAPI, HTTPException, Response, UploadFile
from pydantic import BaseModel, Field as Parameter

from .. import db, report
from ..models import load_config
from ..uncertainty import results

from contextlib import asynccontextmanager
from fastapi.responses import JSONResponse
from .. import scheduler, store
from . import account
from .platform import aggregator, router


@asynccontextmanager
async def lifespan(app):
    store.load_env_file()  # so ADVISOR_* settings in .env apply
    app.state.scheduler = scheduler.start()
    yield
    if app.state.scheduler:
        app.state.scheduler.shutdown(wait=False)


app = FastAPI(title="Green Carbon", lifespan=lifespan)
app.include_router(account.router)
app.include_router(router)
# Field uploads, results, reports and the assistant: aggregators only.
data = APIRouter(dependencies=[Depends(aggregator)])


@app.exception_handler(Exception)
async def friendly_error(request, exc):
    import logging

    logging.exception("API request failed", exc_info=exc)
    return JSONResponse(
        {"detail": "The service could not complete this request."}, status_code=500
    )


MAX_CSV = 5 * 1024 * 1024


@data.post("/fields")
def upload(file: UploadFile):
    content = file.file.read(MAX_CSV + 1)
    if len(content) > MAX_CSV:
        raise HTTPException(413, "Split the file: CSV imports are limited to 5 MB.")
    return db.import_csv(content, load_config())


@data.get("/fields")
def fields(year: int | None = None):
    return db.list_records(year=year)


@data.get("/results")
def annual(year: int):
    return results(fields(year), load_config())


@data.get("/results/{field_id}")
def detail(field_id: str, year: int | None = None):
    rows = [f for f in fields(year) if f.field_id == field_id]
    if not rows:
        raise HTTPException(404, "Field record not found")
    if len(rows) > 1:
        raise HTTPException(409, "Select a year for this field")
    return results(rows, load_config())["fields"][0]


def export(kind, year):
    records, config = fields(year), load_config()
    result = results(records, config)
    if kind == "pdf":
        content, mime = report.pdf(result, year), "application/pdf"
    else:
        content = report.excel(records, result, config)
        mime = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    return Response(
        content,
        media_type=mime,
        headers={
            "Content-Disposition": f'attachment; filename="green-carbon-{year}.{kind}"'
        },
    )


@data.get("/report.xlsx")
def workbook(year: int):
    return export("xlsx", year)


@data.get("/report.pdf")
def document(year: int):
    return export("pdf", year)


class Question(BaseModel):
    project: str | None = None
    question: str = Parameter(min_length=1, max_length=2000)
    year: int | None = None


@data.post("/chat")
def chat(request: Question):
    from ..assistant.agent import answer

    trace = dict(tools=[], citations=[])
    token = db.project_scope.set(request.project)
    try:
        from .. import planner
        from ..assistant import tools
        from ..assistant.agent import format_data
        from ..auth import demo_enabled

        question = request.question.strip()
        if (
            demo_enabled()
            and request.project == "niigata-demo"
            and request.year in (2025, 2026)
            and question in planner.QUESTIONS
            and ("2026" not in question or request.year == 2026)
        ):
            action, source = planner.route(question)
            tool = {
                "total": tools.get_total_reduction,
                "monthly": tools.get_monthly_reduction,
                "rank": tools.rank_fields,
            }[action]
            result = tool(request.year, 5) if action == "rank" else tool(request.year)
            trace["tools"].append(tool.__name__)
            trace["source"] = source
            message = (
                format_data(tool.__name__, result, not question.isascii())
                if result and "error" not in result
                else "No data / データなし"
            )
            return {"answer": message, **trace}
        return {"answer": answer(request.question, request.year, trace=trace), **trace}
    finally:
        db.project_scope.reset(token)


app.include_router(data)
