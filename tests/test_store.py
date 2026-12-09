import sqlite3
from greencarbon import store as s
from greencarbon.seed import seed
from greencarbon.db import list_records
from greencarbon.migrate import migrate
from greencarbon.models import Field
from greencarbon.polygons import import_polygons
import json


def test_seed_and_polygon(database, tmp_path):
    assert seed()["saved"] == 40
    assert seed()["saved"] == 0
    assert len(list_records(None, 2026)) == 20
    with s.transaction() as conn:
        field = s.find(conn, s.fields, "N-01")
        assert (
            len(
                conn.execute(
                    s.audit.select().where(s.audit.c.entity == "drainage_declarations")
                ).all()
            )
            == 40
        )
    file = tmp_path / "local.geojson"
    file.write_text(
        json.dumps({"features": [{"properties": {}, "geometry": field["geometry"]}]})
    )
    assert import_polygons(file) == 1


def test_migration(database, tmp_path, row):
    db = tmp_path / "old.db"
    with sqlite3.connect(db) as conn:
        conn.execute("CREATE TABLE fields(field_id TEXT, year INTEGER, payload TEXT)")
        conn.execute(
            "INSERT INTO fields VALUES(?,?,?)",
            (row["field_id"], 2025, Field.model_validate(row).model_dump_json()),
        )
    assert migrate(db) == 1
    assert migrate(db) == 0
    assert list_records()[0] == Field.model_validate(row)
