"""Manual imports use WGS84 longitude/latitude. No downloads or archive extraction."""

import json
from io import BytesIO
from pathlib import Path
from zipfile import ZipFile

import shapefile
from shapely.geometry import Point, box, mapping, shape
from . import store as s
from .models import load_config


def approximate(lat, lon):
    d = load_config()["point_buffer_deg"]["value"]
    return mapping(box(lon - d, lat - d, lon + d, lat + d))


def features(path):
    if path.suffix.lower() != ".zip":
        return json.loads(path.read_text(encoding="utf-8-sig"))["features"]
    with ZipFile(path) as archive:
        names = {Path(n).suffix.lower(): n for n in archive.namelist()}
        parts = {
            ext: BytesIO(archive.read(names["." + ext]))
            for ext in ["shp", "shx", "dbf"]
        }
        with shapefile.Reader(**parts) as reader:
            return [r.__geo_interface__ for r in reader.iterShapeRecords()]


def projected(geometry):
    """The polygon in metres (local UTM zone)."""
    from rasterio.warp import transform_geom

    zone = int((shape(geometry).centroid.x + 180) // 6) + 1
    return shape(transform_geom("EPSG:4326", f"EPSG:{32600+zone}", geometry))


def inclusion_problem(conn, season, field):
    """Why this land can't be counted, or None. Stops double counting and inflated areas."""
    limits = load_config()
    if field["approximate"]:
        return "Import the field's real boundary before including it."
    own = projected(field["geometry"])
    declared = season["inputs"]["area_ha"]
    if abs(declared * 10_000 - own.area) > own.area * limits["area_tolerance"]["value"]:
        return (
            f"The declared area ({declared:g} ha) does not match the boundary"
            f" ({own.area / 10_000:.2f} ha)."
        )
    others = conn.execute(
        s.sa.select(s.fields.c.id, s.fields.c.geometry, s.checks.c.payload)
        .join(s.seasons, s.seasons.c.field_id == s.fields.c.id)
        .join(s.checks, s.checks.c.season == s.seasons.c.id)
        .where(s.seasons.c.year == season["year"], s.fields.c.id != field["id"])
    )
    boundary = shape(field["geometry"])
    for ident, geometry, check in others:
        if not check.get("included") or not boundary.intersects(shape(geometry)):
            continue
        # Same zone for both, so the shared area is comparable
        common = projected(mapping(boundary.intersection(shape(geometry)))).area
        if common > own.area * limits["overlap_tolerance"]["value"]:
            return f"This land overlaps {ident}, which is already included."
    return None


BOUNDARY_CHANGED = "The boundary changed. Re-check the evidence, then review the field again."


def replace_boundary(conn, field, polygon, actor):
    """Store a new boundary and withdraw every decision made about the old one."""
    from . import photos

    if not field["approximate"] and shape(field["geometry"]).equals(polygon):
        return False
    # Seasons first, in one order: approving, including and declaring lock them too
    seasons = (
        conn.execute(
            s.seasons.select()
            .where(s.seasons.c.field_id == field["id"])
            .order_by(s.seasons.c.id)
            .with_for_update()
        )
        .mappings()
        .all()
    )
    new = dict(geometry=mapping(polygon), approximate=False)
    conn.execute(s.fields.update().where(s.fields.c.id == field["id"]).values(**new))
    before = dict(geometry=field["geometry"], approximate=field["approximate"])
    for season in seasons:
        sid = season["id"]
        # Also changes the revision that pending reports were prepared from
        s.log(conn, actor, "fields", field["id"], sid, before, new)
        decl = s.find(conn, s.declarations, sid)
        if decl:
            photos.reassess(conn, sid, new["geometry"], decl["payload"], actor)
        check = s.find(conn, s.checks, sid)
        if check:
            kept = {k: v for k, v in check["payload"].items() if k != "included"}
            stale = dict(
                status="insufficient", satellite_status="insufficient", reason=BOUNDARY_CHANGED
            )
            s.change(conn, s.checks, sid, sid, kept | stale, actor)
    return True


def import_polygons(path, db=None, actor="polygon-import"):
    candidates = []
    for ft in features(Path(path)):
        poly = shape(ft["geometry"])
        if (
            poly.geom_type not in {"Polygon", "MultiPolygon"}
            or poly.is_empty
            or not poly.is_valid
        ):
            raise ValueError("Invalid polygon")
        xmin, ymin, xmax, ymax = poly.bounds
        if not (-180 <= xmin <= xmax <= 180 and -90 <= ymin <= ymax <= 90):
            raise ValueError("Convert polygon coordinates to WGS84 before import")
        candidates.append(
            (str(ft["properties"].get("field_id", ft.get("id", ""))), poly)
        )
    matched = 0
    with s.transaction(db) as conn:
        known = set(conn.execute(s.sa.select(s.fields.c.id)).scalars())
        # A polygon labelled for one field is never given to another that happens to lie there
        unlabelled = [poly for ident, poly in candidates if ident not in known]
        for field in conn.execute(s.fields.select().order_by(s.fields.c.id)).mappings().all():
            point = Point(field["lon"], field["lat"])
            exact = [poly for ident, poly in candidates if ident == field["id"]]
            matches = exact or [poly for poly in unlabelled if poly.covers(point)]
            if len(matches) == 1:
                replace_boundary(conn, field, matches[0], actor)
                matched += 1
    return matched


if __name__ == "__main__":
    import sys

    print("Matched", import_polygons(sys.argv[1]), "fields")
