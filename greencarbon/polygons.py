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


def import_polygons(path, db=None):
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
        for field in conn.execute(s.fields.select()).mappings():
            point = Point(field["lon"], field["lat"])
            exact = [poly for ident, poly in candidates if ident == field["id"]]
            matches = exact or [poly for _, poly in candidates if poly.covers(point)]
            if len(matches) == 1:
                conn.execute(
                    s.fields.update()
                    .where(s.fields.c.id == field["id"])
                    .values(geometry=mapping(matches[0]), approximate=False)
                )
                matched += 1
    return matched


if __name__ == "__main__":
    import sys

    print("Matched", import_polygons(sys.argv[1]), "fields")
