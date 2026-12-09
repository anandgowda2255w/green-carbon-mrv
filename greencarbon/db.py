import csv
from contextvars import ContextVar
import io

import sqlalchemy as sa
from . import store as s
from .models import Field
from .polygons import approximate
from .validation import validate


def save(
    conn,
    field,
    actor="csv-import",
    project="imports",
    farmer=None,
    geometry=None,
    synthetic=False,
):
    sid = f"{field.field_id}:{field.year}"
    if s.find(conn, s.seasons, sid):
        return False
    farmer = farmer or project + "/" + field.farmer_name
    for tbl, values in [
        (s.projects, dict(id=project, name=project, methodology="simplified_ipcc")),
        (s.farmers, dict(id=farmer, project=project, name=field.farmer_name)),
        (
            s.fields,
            dict(
                id=field.field_id,
                farmer=farmer,
                lat=field.lat,
                lon=field.lon,
                geometry=geometry or approximate(field.lat, field.lon),
                approximate=geometry is None,
                synthetic=synthetic or field.field_id.startswith("SYN-"),
            ),
        ),
    ]:
        conn.execute(s.insert_for(conn, tbl).values(**values).on_conflict_do_nothing())
    data = field.model_dump(mode="json")
    decl = {k: data.pop(k) for k in ["drainage_start", "drainage_end"]}
    conn.execute(
        s.seasons.insert().values(
            id=sid, field_id=field.field_id, year=field.year, inputs=data
        )
    )
    s.change(conn, s.declarations, sid, sid, decl, actor)
    return True


project_scope = ContextVar("project_scope", default=None)


def list_records(path=None, year=None):
    stmt = (
        sa.select(s.seasons.c.inputs, s.declarations.c.payload)
        .join(s.declarations, s.declarations.c.season == s.seasons.c.id)
        .order_by(s.seasons.c.year, s.seasons.c.field_id)
    )
    if year is not None:
        stmt = stmt.where(s.seasons.c.year == year)
    if project_scope.get():
        stmt = (
            stmt.join(s.fields, s.fields.c.id == s.seasons.c.field_id)
            .join(s.farmers, s.farmers.c.id == s.fields.c.farmer)
            .where(s.farmers.c.project == project_scope.get())
        )
    with s.engine(s.location(path)).connect() as conn:
        return [
            Field.model_validate(inputs | decl)
            for inputs, decl in conn.execute(stmt)
            if decl.get("drainage_start") and decl.get("drainage_end")
        ]


def import_csv(data, config, path=None):
    saved, errors = 0, []
    try:
        reader = csv.DictReader(
            io.StringIO(data.decode("utf-8-sig"), newline=""), strict=True
        )
        headers = reader.fieldnames or []
        if len(set(headers)) != len(headers) or not set(Field.model_fields) <= set(
            headers
        ):
            raise ValueError("Missing required or duplicate CSV headers")
        with s.transaction(path) as conn:
            row = 1
            while True:
                row += 1
                try:
                    raw = next(reader)
                except StopIteration:
                    break
                except csv.Error as exc:
                    errors.append(
                        dict(
                            row=row, field="csv", message="Invalid CSV record or header"
                        )
                    )
                    continue
                if None in raw:
                    errors.append(
                        dict(row=row, field="csv", message="Unexpected extra cells")
                    )
                    continue
                field, found = validate(raw, row, config)
                errors.extend(found)
                if field:
                    if save(conn, field):
                        saved += 1
                    else:
                        errors.append(
                            dict(
                                row=row,
                                field="field_id",
                                message="Duplicate field_id and year",
                            )
                        )
    except (UnicodeError, csv.Error, ValueError) as exc:
        return dict(
            saved=0,
            errors=[dict(row=locals().get("row", 1), field="csv", message=str(exc))],
        )
    return dict(saved=saved, errors=errors)
