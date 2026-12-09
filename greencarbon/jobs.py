"""Background jobs. Progress lives in the jobs table, so any API worker can report it."""

import logging
from datetime import datetime, timezone
from uuid import uuid4

from . import satellite, store as s


def create(kind, total, ident=None, path=None):
    ident = ident or f"{kind}:{uuid4().hex[:12]}"
    with s.transaction(path) as conn:
        conn.execute(
            s.jobs.insert().values(
                id=ident,
                kind=kind,
                status="running",
                total=total,
                done=0,
                failed=0,
                errors=[],
                created=datetime.now(timezone.utc).isoformat(),
            )
        )
    return ident


def get(ident, path=None):
    with s.reader(path) as conn:
        row = s.find(conn, s.jobs, ident)
        return dict(row) if row else None


def step(ident, sid, error=None, path=None):
    """Count one finished item. A failure keeps its season id and error type."""
    with s.transaction(path) as conn:
        job = s.find(conn, s.jobs, ident)
        values = dict(done=job["done"] + 1)
        if error is not None:
            message = f"{type(error).__name__}: {error}"[:300]
            values = dict(
                failed=job["failed"] + 1,
                errors=[*job["errors"], dict(sid=sid, error=message)],
            )
        conn.execute(s.jobs.update().where(s.jobs.c.id == ident).values(**values))


def finish(ident, path=None):
    with s.transaction(path) as conn:
        conn.execute(
            s.jobs.update().where(s.jobs.c.id == ident).values(status="finished")
        )


def run_recheck(ident, sids, actor, path=None):
    """One transaction per field: a failed field is recorded and the others still commit."""
    for sid in sids:
        try:
            satellite.recheck(sid, actor, path)
            step(ident, sid, None, path)
        except Exception as exc:
            logging.exception("Re-check failed for %s", sid)
            step(ident, sid, exc, path)
    finish(ident, path)
