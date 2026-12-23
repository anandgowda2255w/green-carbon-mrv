"""Private originals and GPS-free thumbnails. Only metadata affects review status."""

import base64
import hashlib
import io
import json
import logging
import os
from datetime import datetime
from pathlib import Path
from typing import Literal

from PIL import Image, ImageOps
from pydantic import BaseModel
from rasterio.warp import transform_geom
from shapely.geometry import Point, mapping, shape
from . import local_ai, store as s
from .models import ROOT, load_config


class PhotoReused(ValueError):
    pass


class Vision(BaseModel):
    surface: Literal["dry_or_cracked", "standing_water", "unclear"]


def degrees(values, ref):
    d, m, sec = map(float, values)
    return (d + m / 60 + sec / 3600) * (-1 if ref in ("S", "W", b"S", b"W") else 1)


def metadata(image):
    exif = image.getexif()
    gps = exif.get_ifd(34853)
    stamp = exif.get_ifd(34665).get(36867) or exif.get(36867)
    point = day = None
    try:
        point = (degrees(gps[4], gps[3]), degrees(gps[2], gps[1]))
    except (KeyError, TypeError, ValueError, ZeroDivisionError):
        pass
    try:
        day = str(datetime.strptime(stamp, "%Y:%m:%d %H:%M:%S").date())
    except (TypeError, ValueError):
        pass
    return point, day


def assess(point, day, geometry, decl, buffer_m):
    if (
        not point
        or not day
        or not all(decl.get(k) for k in ("drainage_start", "drainage_end"))
    ):
        return "unverifiable"
    poly = shape(geometry)
    zone = int((poly.centroid.x + 180) // 6) + 1
    crs = f"EPSG:{32600+zone}"
    projected = shape(transform_geom("EPSG:4326", crs, geometry))
    p = shape(transform_geom("EPSG:4326", crs, mapping(Point(point))))
    return (
        "consistent"
        if projected.buffer(buffer_m).covers(p)
        and decl["drainage_start"] <= day <= decl["drainage_end"]
        else "conflict"
    )


def reassess(conn, sid, geometry, decl, actor):
    """Compare a season's photos with its current boundary and dates."""
    photos = s.evidence.select().where(
        s.evidence.c.season == sid, s.evidence.c.kind == "photo"
    )
    for row in conn.execute(photos).mappings().all():
        payload = row["payload"]
        assessment = assess(
            payload.get("point"),
            payload.get("date"),
            geometry,
            decl,
            load_config()["photo_buffer_m"]["value"],
        )
        payload = payload | dict(assessment=assessment)
        s.change(conn, s.evidence, row["id"], sid, payload, actor, kind="photo")


def vision(thumbnail, client=None):
    if client is None and os.getenv("ENABLE_PHOTO_VISION", "0") != "1":
        return None
    try:
        result = (client or local_ai.client()).chat(
            model=os.getenv("VISION_MODEL", "qwen2.5vl"),
            format=Vision.model_json_schema(),
            messages=[
                {
                    "role": "user",
                    "content": "Classify the field surface.",
                    "images": [base64.b64encode(thumbnail).decode()],
                }
            ],
        )
        return Vision.model_validate_json(result.message.content).surface
    except Exception:
        logging.exception("Optional photo classifier failed")
        return "unclear"


def combine(conn, sid, result):
    status = result.get("satellite_status", result["status"])
    conflicts = [
        r
        for r in conn.execute(
            s.evidence.select().where(
                (s.evidence.c.season == sid) & (s.evidence.c.kind == "photo")
            )
        ).mappings()
        if r["payload"]["assessment"] == "conflict"
    ]
    if conflicts:
        result = {k: v for k, v in result.items() if k != "included"}
    return result | dict(
        status="suspicious" if conflicts else status,
        photo_conflicts=len(conflicts),
        satellite_status=status,
    )


def prepare(raw, folder=None):
    """Decode, store and classify an upload. Runs with no database transaction open."""
    if len(raw) > 12 * 1024 * 1024:
        raise ValueError("Maximum image size is 12 MiB")
    with Image.open(io.BytesIO(raw)) as image:
        if (
            image.format not in ("JPEG", "PNG")
            or image.width * image.height > 25_000_000
        ):
            raise ValueError("Use a JPEG or PNG under 25 megapixels")
        suffix = ".jpg" if image.format == "JPEG" else ".png"
        point, day = metadata(image)
        reduced = ImageOps.exif_transpose(image).convert("RGB")
        reduced.thumbnail((480, 480))
        thumb = io.BytesIO()
        reduced.save(thumb, format="JPEG", quality=82, exif=b"")
    ident = hashlib.sha256(raw).hexdigest()
    folder = Path(folder or os.getenv("PHOTO_DIR") or ROOT / "data/photos")
    folder.mkdir(parents=True, exist_ok=True)
    (folder / (ident + suffix)).write_bytes(raw)
    (folder / (ident + "-thumb.jpg")).write_bytes(thumb.getvalue())
    return dict(
        ident=ident,
        date=day,
        point=point,
        vision=vision(thumb.getvalue()),  # optional local model call
        thumbnail=ident + "-thumb.jpg",
        original=ident + suffix,
    )


def record(conn, sid, prepared, actor):
    """Assess the prepared photo against the field and write it in the caller's transaction."""
    season = s.find(conn, s.seasons, sid)
    field = s.find(conn, s.fields, season["field_id"])
    decl = s.find(conn, s.declarations, sid)["payload"]
    # One photo can only show one field in one season
    reused = conn.execute(
        s.sa.select(s.evidence.c.id).where(
            s.evidence.c.kind == "photo",
            s.evidence.c.season != sid,
            s.evidence.c.payload["original"].as_string() == prepared["original"],
        )
    ).first()
    if reused:
        raise PhotoReused("This photo was already used for another field or season.")
    info = {k: v for k, v in prepared.items() if k != "ident"}
    result = info | dict(
        assessment=assess(
            prepared["point"],
            prepared["date"],
            field["geometry"],
            decl,
            load_config()["photo_buffer_m"]["value"],
        ),
        source="uploaded photo",
    )
    ident = hashlib.sha256(sid.encode() + prepared["ident"].encode()).hexdigest()
    s.change(conn, s.evidence, ident, sid, result, actor, kind="photo")
    old = s.find(conn, s.checks, sid)
    current = (
        old["payload"]
        if old
        else dict(status="insufficient", windows=[], reason="No satellite check")
    )
    s.change(conn, s.checks, sid, sid, combine(conn, sid, current), actor)
    return result
