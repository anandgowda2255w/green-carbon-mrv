from fastapi import FastAPI, HTTPException, Response, UploadFile
from pydantic import BaseModel, Field as Parameter

from .. import db, report
from ..models import load_config
from ..uncertainty import results

from contextlib import asynccontextmanager
from fastapi.responses import JSONResponse
from .. import scheduler, store
from .platform import router


@asynccontextmanager
async def lifespan(app):
    store.load_env_file()  # so ADVISOR_* settings in .env apply
    app.state.scheduler = scheduler.start()
    yield
    if app.state.scheduler:
        app.state.scheduler.shutdown(wait=False)


app = FastAPI(title="Green Carbon", lifespan=lifespan)
app.include_router(router)


@app.middleware("http")
async def demo_scope(request, call_next):
    if request.headers.get(
        "x-demo-user", "aggregator"
    ) != "aggregator" and not request.url.path.startswith("/mrv/"):
        return JSONResponse({"detail": "Aggregator role required."}, status_code=403)
    return await call_next(request)


@app.exception_handler(Exception)
async def friendly_error(request, exc):
    import logging

    logging.exception("API request failed", exc_info=exc)
    return JSONResponse(
        {"detail": "The service could not complete this request."}, status_code=500
    )


@app.post("/fields")
def upload(file: UploadFile):
    return db.import_csv(file.file.read(), load_config())


@app.get("/fields")
def fields(year: int | None = None):
    return db.list_records(year=year)


@app.get("/results")
def annual(year: int):
    return results(fields(year), load_config())


@app.get("/results/{field_id}")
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


@app.get("/report.xlsx")
def workbook(year: int):
    return export("xlsx", year)


@app.get("/report.pdf")
def document(year: int):
    return export("pdf", year)


class Question(BaseModel):
    project: str | None = None
    question: str = Parameter(min_length=1)
    year: int | None = None


@app.post("/chat")
def chat(request: Question):
    from ..assistant.agent import answer

    trace = dict(tools=[], citations=[])
    token = db.project_scope.set(request.project)
    try:
        return {"answer": answer(request.question, request.year, trace=trace), **trace}
    finally:
        db.project_scope.reset(token)
