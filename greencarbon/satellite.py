"""Sentinel-1 RTC evidence. A VV classification is an observation, not proof."""

import hashlib
import json
import os
from collections import Counter
from datetime import date, timedelta
from pathlib import Path
from tempfile import NamedTemporaryFile

import numpy as np
from . import store as s
from .models import ROOT, load_config


# Seeded field N-01 is index 0. Five patterns so the demo shows every status.
PATTERNS = ["verified", "suspicious", "insufficient", "verified", "unconfirmed"]


def synthetic_scenes(field_id, start):
    fixture = json.loads((ROOT / "data/fixtures/satellite.json").read_text())
    index = (
        sum(field_id.encode())
        if not field_id.startswith("N-")
        else int(field_id[2:]) - 1
    )
    pattern = PATTERNS[index % len(PATTERNS)]
    return [
        dict(
            date=str(start + timedelta(days=offset)),
            vv=vv,
            vh=vh,
            pixels=pixels,
            orbit=fixture["orbit"],
            scene=f"synthetic-{offset}",
            source="synthetic fixture",
        )
        for offset, vv, vh, pixels in fixture[pattern]
    ]


def summarize_rasters(vv_href, vh_href, geometry):
    import rasterio
    from rasterio.mask import mask
    from rasterio.warp import transform_geom

    bands = []
    for href in [vv_href, vh_href]:
        with rasterio.open(href) as src:
            polygon = transform_geom("EPSG:4326", src.crs, geometry)
            try:
                cut, _ = mask(src, [polygon], crop=True, indexes=1, filled=False)
            except ValueError:
                return None, None, 0
            bands.append(cut.astype(float).filled(np.nan))
    vv, vh = bands
    valid = np.isfinite(vv) & np.isfinite(vh) & (vv > 0) & (vh > 0)
    count = int(valid.sum())
    if not count:
        return None, None, 0
    return (
        float(np.median(10 * np.log10(vv[valid]))),
        float(np.median(10 * np.log10(vh[valid]))),
        count,
    )


def live_scenes(geometry, start, end, cache=None):
    import planetary_computer as pc
    from pystac_client import Client

    cache = Path(cache or ROOT / "data/cache/satellite")
    cache.mkdir(parents=True, exist_ok=True)
    token = hashlib.sha256(
        json.dumps([geometry, start, end], sort_keys=True).encode()
    ).hexdigest()
    file = cache / (token + ".json")
    if file.exists():
        return json.loads(file.read_text())
    catalog = Client.open("https://planetarycomputer.microsoft.com/api/stac/v1")
    items = catalog.search(
        collections=["sentinel-1-rtc"],
        intersects=geometry,
        datetime=f"{start}T00:00:00Z/{end}T23:59:59Z",
    ).items()
    rows = []
    for item in items:
        if not {"vv", "vh"} <= item.assets.keys():
            vv, vh, count = None, None, 0
        else:
            urls = [pc.sign(item.assets[k].href) for k in ("vv", "vh")]
            vv, vh, count = summarize_rasters(*urls, geometry)
        props = item.properties
        rows.append(
            dict(
                scene=item.id,
                orbit=f"{props.get('sat:orbit_state', 'unknown')}-{props.get('sat:relative_orbit', 'unknown')}",
                date=item.datetime.date().isoformat(),
                vv=vv,
                vh=vh,
                pixels=count,
                source="Copernicus Sentinel-1 RTC via Planetary Computer",
            )
        )
    with NamedTemporaryFile(mode="w", dir=cache, delete=False) as tmp:
        json.dump(rows, tmp)
    os.replace(tmp.name, file)
    return rows


def short(day):
    return day[5:]  # "2026-06-20" -> "06-20"


def gap_reason(windows, start, end):
    declared = f"declared {short(start)} to {short(end)}"
    if not windows:
        return "No dry window detected; " + declared
    found = ", ".join(f"{short(w['start'])} to {short(w['end'])}" for w in windows)
    plural = "s" if len(windows) > 1 else ""
    return f"Detected dry window{plural} {found}; {declared}"


def detect(scenes, start, end, config):
    """Classify scenes, keep the orbit with most valid scenes, compare with the declaration.

    Statuses: insufficient (too few valid scenes), verified (declaration inside a
    detected window's brackets), suspicious (flooded scene inside the declared
    window), unconfirmed (enough scenes, no contradiction, but no matching window).
    """
    rows = []
    for scene in sorted(scenes, key=lambda x: x["date"]):
        valid = (
            scene["pixels"] >= config["min_pixels"]["value"] and scene["vv"] is not None
        )
        rows.append(
            scene
            | dict(
                orbit=scene.get("orbit") or "unknown",
                flooded=(
                    scene["vv"] < config["vv_threshold_db"]["value"] if valid else None
                ),
                reason="" if valid else "Too few paired valid pixels",
            )
        )
    # Different orbits see the field from different angles; do not mix them.
    counts = Counter(r["orbit"] for r in rows if r["flooded"] is not None)
    orbit = max(sorted(counts), key=counts.get) if counts else None
    for r in rows:
        if r["flooded"] is not None and r["orbit"] != orbit:
            r["reason"] = "Other orbit, not used for detection"
    valid = [r for r in rows if r["flooded"] is not None and r["orbit"] == orbit]
    needed = config["min_scenes"]["value"]
    result = dict(
        status="insufficient",
        windows=[],
        orbit=orbit,
        reason=f"{len(valid)} valid scenes; at least {needed} needed",
    )
    if len(valid) < needed:
        return rows, result
    if not start or not end:
        result.update(status="unconfirmed", reason="Declared window is incomplete")
        return rows, result
    wet = dry_first = dry_last = None
    for r in valid:
        day = r["date"]
        if r["flooded"]:
            if wet and dry_first:
                result["windows"].append(
                    dict(
                        start=dry_first,
                        end=dry_last,
                        start_bracket=[wet, dry_first],
                        end_bracket=[dry_last, day],
                    )
                )
            wet, dry_first, dry_last = day, None, None
        elif wet:
            dry_first = dry_first or day
            dry_last = day
    for w in result["windows"]:
        if (
            w["start_bracket"][0] <= start <= w["start_bracket"][1]
            and w["end_bracket"][0] <= end <= w["end_bracket"][1]
        ):
            result.update(
                status="verified",
                reason="Declaration falls within both transition brackets",
            )
            return rows, result
    if (
        valid[0]["date"] <= start
        and valid[-1]["date"] >= end
        and any(r["flooded"] and start < r["date"] < end for r in valid)
    ):
        result.update(
            status="suspicious", reason="Flooded observation within declared dry window"
        )
    else:
        result.update(
            status="unconfirmed", reason=gap_reason(result["windows"], start, end)
        )
    return rows, result


def scenes_for(field, season):
    """Scene summaries for one field season. Fixture, disk cache or network; never the database."""
    if field["synthetic"]:
        # Anchored to the original synthetic observation calendar, independent of edits.
        return synthetic_scenes(field["id"], date(season["year"], 6, 18))
    if not field["approximate"]:
        return live_scenes(
            field["geometry"],
            season["inputs"]["season_start"],
            season["inputs"]["season_end"],
        )
    return []


def record(conn, sid, scenes, actor, config=None):
    """Write scene evidence and the verification result inside the caller's transaction."""
    from .photos import combine

    config = config or load_config()
    decl = s.find(conn, s.declarations, sid)["payload"]
    rows, result = detect(
        scenes, decl.get("drainage_start"), decl.get("drainage_end"), config
    )
    for r in rows:
        s.change(
            conn,
            s.evidence,
            sid + "/sat/" + r["scene"],
            sid,
            r,
            actor,
            kind="satellite",
        )
    result["satellite_status"] = result["status"]
    result = combine(conn, sid, result)
    old = s.find(conn, s.checks, sid)
    if old and old["payload"].get("included") and result["status"] == "verified":
        if result == {k: v for k, v in old["payload"].items() if k != "included"}:
            result["included"] = True
    s.change(conn, s.checks, sid, sid, result, actor)
    return result


class BoundaryChanged(RuntimeError):
    """The field got a new boundary while its scenes were being fetched."""


def record_for(conn, sid, field, scenes, actor):
    """Record scenes fetched for ``field``, unless they show land that is no longer its own."""
    season = conn.execute(
        s.seasons.select().where(s.seasons.c.id == sid).with_for_update()
    ).mappings().first()
    if s.find(conn, s.fields, season["field_id"])["geometry"] != field["geometry"]:
        raise BoundaryChanged("The boundary changed during the check. Try again.")
    return record(conn, sid, scenes, actor)


def recheck(sid, actor, path=None):
    """Fetch scenes with no transaction open, then write in one short transaction."""
    with s.reader(path) as conn:
        season = s.find(conn, s.seasons, sid)
        field = s.find(conn, s.fields, season["field_id"])
    scenes = scenes_for(field, season)
    with s.transaction(path) as conn:
        return record_for(conn, sid, field, scenes, actor)
