"""SQLAlchemy Core tables and transaction-scoped audit events."""

import os
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from functools import lru_cache

import sqlalchemy as sa
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.dialects.postgresql import insert as pg_insert
from .models import ROOT

meta = sa.MetaData()
C = sa.Column
S = sa.String
I = sa.Integer
J = sa.JSON


def table(name, *columns):
    return sa.Table(name, meta, *columns)


def key(name="id"):
    return C(name, S, primary_key=True)


def ref(name, target):
    return C(name, S, sa.ForeignKey(target), nullable=False)


projects = table("projects", key(), C("name", S), C("methodology", S, nullable=False))
farmers = table("farmers", key(), ref("project", "projects.id"), C("name", S))
fields = table(
    "fields",
    key(),
    ref("farmer", "farmers.id"),
    C("geometry", J),
    C("approximate", sa.Boolean),
    C("synthetic", sa.Boolean),
    C("lat", sa.Float),
    C("lon", sa.Float),
)
seasons = table(
    "seasons",
    key(),
    ref("field_id", "fields.id"),
    C("year", I),
    C("inputs", J),
    sa.UniqueConstraint("field_id", "year"),
)
declarations = table(
    "drainage_declarations", key(), ref("season", "seasons.id"), C("payload", J)
)
evidence = table(
    "evidence", key(), ref("season", "seasons.id"), C("kind", S), C("payload", J)
)
checks = table(
    "verification_results", key(), ref("season", "seasons.id"), C("payload", J)
)
reviews = table("report_reviews",key(),ref("season","seasons.id"),C("payload",J))
alerts = table("alerts", key(), ref("season", "seasons.id"), C("payload", J))
audit = table(
    "audit_log",
    C("id", I, primary_key=True),
    C("actor", S),
    C("entity", S),
    C("record", S),
    C("season", S),
    C("at", S),
    C("before", J),
    C("after", J),
)
jobs = table(
    "jobs",
    key(),
    C("kind", S),
    C("status", S),
    C("total", I),
    C("done", I),
    C("failed", I),
    C("errors", J),
    C("created", S),
)
# Sign-in accounts. A farmer account's id is its farmer id, so ownership checks stay the same.
users = table(
    "users",
    key(),
    C("role", S, nullable=False),  # "aggregator" or "farmer"
    C("password_hash", S, nullable=False),
)
chunks = table(
    "document_chunks",
    C("id", I, primary_key=True),
    C("file", S, index=True),
    C("version", S),
    C("page", I),
    C("text", S),
    C("vector", sa.LargeBinary),
)


def insert_for(conn, tbl):
    return (pg_insert if conn.dialect.name == "postgresql" else sqlite_insert)(tbl)


@lru_cache(maxsize=16)
def engine(path):
    if isinstance(path, Path):
        db = sa.create_engine(
            sa.URL.create("sqlite", database=str(path)), connect_args={"timeout": 30}
        )

        @sa.event.listens_for(db, "connect")
        def foreign_keys(connection, _):
            connection.execute("PRAGMA foreign_keys=ON")

    else:
        # Also supports transaction poolers that reuse server-side sessions.
        db = sa.create_engine(
            path, pool_pre_ping=True, connect_args={"prepare_threshold": None}
        )
    with db.begin() as conn:
        meta.create_all(conn)
    return db


def load_env_file(path=ROOT / ".env"):
    """Read KEY=VALUE lines from .env. Variables already set in the environment win."""
    if path.exists():
        for line in path.read_text(encoding="utf-8").splitlines():
            key, sep, value = line.partition("=")
            if sep and not key.strip().startswith("#"):
                os.environ.setdefault(key.strip(), value.strip())


def location(path=None):
    """A SQLite path for tests, otherwise the PostgreSQL DATABASE_URL."""
    target = path or os.getenv("MRV_TEST_SQLITE")
    if target:
        return Path(target).resolve()
    load_env_file()
    return os.getenv(
        "DATABASE_URL", "postgresql+psycopg://localhost/green_carbon"
    ).replace("postgresql://", "postgresql+psycopg://", 1)


@contextmanager
def transaction(path=None):
    with engine(location(path)).begin() as conn:
        if conn.dialect.name == "sqlite":
            conn.exec_driver_sql("BEGIN IMMEDIATE")
        yield conn


@contextmanager
def reader(path=None):
    """A read-only connection: no write lock, no long transaction."""
    with engine(location(path)).connect() as conn:
        yield conn


def find(conn, tbl, ident):
    return conn.execute(sa.select(tbl).where(tbl.c.id == ident)).mappings().first()


def change(conn, tbl, ident, season, payload, actor, **extra):
    previous = find(conn, tbl, ident)
    before = previous["payload"] if previous else None
    if before == payload:
        return
    conn.execute(
        insert_for(conn, tbl)
        .values(id=ident, season=season, payload=payload, **extra)
        .on_conflict_do_update(index_elements=["id"], set_={"payload": payload})
    )
    log(conn, actor, tbl.name, ident, season, before, payload)


def log(conn, actor, entity, record, season, before, after):
    """Append one audit row in the caller's transaction."""
    conn.execute(
        audit.insert().values(
            actor=actor,
            entity=entity,
            record=record,
            season=season,
            at=datetime.now(timezone.utc).isoformat(),
            before=before,
            after=after,
        )
    )
