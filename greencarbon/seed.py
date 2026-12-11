"""Reproducible fictional Niigata project. Synthetic footprints and historical seasons."""

from datetime import date, timedelta
from math import cos, radians, sqrt

from shapely.geometry import box, mapping
from . import satellite, store as s, weather
from .db import save
from .models import Field


def footprint(lon, lat, area_ha):
    """Local square with the requested area at the field's latitude."""
    half_side_m = sqrt(area_ha * 10_000) / 2
    dx = half_side_m / (111_320 * cos(radians(lat)))
    dy = half_side_m / 111_000
    return mapping(box(lon - dx, lat - dy, lon + dx, lat + dy))


def seed(path=None):
    """Fixtures are read first; each field season is then written in its own short transaction."""
    count = 0
    for i in range(20):
        farmer = i % 4 + 1
        lon, lat = 138.92 + (i % 5) * 0.007, 37.78 + (i // 5) * 0.006
        for year in (2025, 2026):
            start = date(year, 6, 18)
            field = Field(
                field_id=f"N-{i+1:02d}",
                farmer_name=f"架空農家 {farmer}",
                prefecture="Niigata",
                lat=lat,
                lon=lon,
                area_ha=round(1.2 + i * 0.11, 2),
                year=year,
                season_start=date(year, 5, 1),
                season_end=date(year, 9, 30),
                drainage_start=start,
                drainage_end=start + timedelta(days=9 if i % 4 == 3 else 15),
                past_drainage_days_y1=7,
                past_drainage_days_y2=7,
            )
            review_day = date(year, 6, 17)
            scenes = satellite.synthetic_scenes(field.field_id, start)
            rain = weather.daily(lat, lon, review_day, synthetic=True)
            sid = f"{field.field_id}:{year}"
            with s.transaction(path) as conn:
                added = save(
                    conn,
                    field,
                    "demo-seed",
                    "niigata-demo",
                    f"farmer-{farmer}",
                    footprint(lon, lat, field.area_ha),
                    True,
                )
                if not added:
                    continue
                checked = satellite.record(conn, sid, scenes, "demo-seed")
                weather.record(conn, sid, review_day, rain, "demo-seed")
                if i == 0:
                    s.change(
                        conn,
                        s.checks,
                        sid,
                        sid,
                        checked | {"included": True},
                        "demo-seed",
                    )
            count += 1
    return {"saved": count}


if __name__ == "__main__":
    print("Seeded", seed()["saved"], "synthetic field seasons.")
