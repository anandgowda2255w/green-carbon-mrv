"""One daily forecast and recent modeled precipitation series per location."""

import json
import hashlib
import logging
import os
import time
from datetime import date, datetime, timedelta
from pathlib import Path
from tempfile import NamedTemporaryFile
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo

import requests
from . import store as s
from .models import ROOT, load_config


def daily(lat, lon, today, synthetic=False, cache=None):
    if synthetic:
        fixture = json.loads((ROOT / "data/fixtures/weather.json").read_text())
        return [
            dict(
                date=str(today + timedelta(days=int(n))), rain_mm=v, source="synthetic"
            )
            for n, v in fixture["rain_mm_by_offset"].items()
        ]
    folder = Path(cache or ROOT / "data/cache/weather")
    folder.mkdir(parents=True, exist_ok=True)
    key = hashlib.sha256(f"{lat},{lon},{today}".encode()).hexdigest()
    file = folder / (key + ".json")
    if (
        file.exists()
        and time.time() - file.stat().st_mtime
        < load_config()["weather_cache_hours"]["value"] * 3600
    ):
        return json.loads(file.read_text())
    response = requests.get(
        "https://api.open-meteo.com/v1/forecast",
        params=dict(
            latitude=lat,
            longitude=lon,
            daily="precipitation_sum",
            past_days=7,
            forecast_days=7,
            timezone="Asia/Tokyo",
        ),
        timeout=20,
    )
    response.raise_for_status()
    data = response.json()["daily"]
    rows = [
        dict(date=d, rain_mm=v, source="Open-Meteo modeled weather")
        for d, v in zip(data["time"], data["precipitation_sum"], strict=True)
        if v is not None
    ]
    with NamedTemporaryFile(mode="w", dir=folder, delete=False) as tmp:
        json.dump(rows, tmp)
    os.replace(tmp.name, file)
    return rows


def advice(decl, inputs, rain, today, config):
    import math

    start = (
        date.fromisoformat(decl["drainage_start"])
        if decl.get("drainage_start")
        else None
    )
    end = date.fromisoformat(decl["drainage_end"]) if decl.get("drainage_end") else None
    if not start:
        return dict(days=0, eligible_date=None, alerts=[])
    past = [int(inputs[k]) for k in ("past_drainage_days_y1", "past_drainage_days_y2")]
    baseline = (
        max(past)
        if config["baseline_method"]["value"] == "maximum"
        else sum(past) / len(past)
    )
    target = start + timedelta(
        days=math.ceil(baseline + config["eligibility_days"]["value"]) - 1
    )
    notes = []

    def add(code, severity, ja, en):
        notes.append(dict(code=code, severity=severity, ja=ja, en=en, status="open"))

    if 0 <= (start - today).days <= config["start_reminder_days"]["value"]:
        add(
            "start",
            "info",
            "中干し開始予定日が近づいています。",
            "The planned drainage start is approaching.",
        )
    if end and end < target:
        add(
            "short",
            "warning",
            f"予定終了日は目標より{(target-end).days}日早いです。",
            f"The planned end is {(target-end).days} days before the target.",
        )
    if any(
        max(today, start) <= date.fromisoformat(r["date"]) <= (end or target)
        and r["rain_mm"] >= config["heavy_rain_mm"]["value"]
        for r in rain
    ):
        add(
            "rain",
            "warning",
            "大雨予報。排水口が開いているか確認してください。",
            "Heavy rain may refill the field. Check that the outlets remain open.",
        )
    return dict(
        days=max(0, (min(today, end or today) - start).days + 1),
        eligible_date=str(target),
        alerts=notes,
    )


def rain_for(field, today):
    """Rain series for a field. Fixture, disk cache or network; never the database."""
    return daily(field["lat"], field["lon"], today, field["synthetic"])


def record(conn, sid, today, rain, actor="daily-advisor"):
    """Write rain evidence and alerts inside the caller's transaction."""
    season = s.find(conn, s.seasons, sid)
    for r in rain:
        s.change(
            conn, s.evidence, sid + "/rain/" + r["date"], sid, r, actor, kind="weather"
        )
    result = advice(
        s.find(conn, s.declarations, sid)["payload"],
        season["inputs"],
        rain,
        today,
        load_config(),
    )
    active = set()
    for alert in result["alerts"]:
        ident = sid + "/" + alert["code"]
        active.add(ident)
        old = s.find(conn, s.alerts, ident)
        if old and old["payload"].get("active") and old["payload"]["en"] == alert["en"]:
            alert["status"] = old["payload"]["status"]
        s.change(conn, s.alerts, ident, sid, alert | {"active": True}, actor)
    for row in conn.execute(
        s.alerts.select().where(s.alerts.c.season == sid)
    ).mappings():
        if row["id"] not in active:
            s.change(
                conn,
                s.alerts,
                row["id"],
                sid,
                row["payload"] | {"active": False},
                actor,
            )
    return result


LOCAL_HOSTS = ("localhost", "127.0.0.1", "::1")


def webhook_allowed(url):
    """https to a host in ADVISOR_WEBHOOK_ALLOWLIST, or any scheme to localhost."""
    parts = urlsplit(url)
    allowlist = {
        host.strip().lower()
        for host in os.getenv("ADVISOR_WEBHOOK_ALLOWLIST", "").split(",")
        if host.strip()
    }
    if parts.hostname in LOCAL_HOSTS:
        return parts.scheme in ("http", "https")
    return parts.scheme == "https" and parts.hostname in allowlist


def notify(messages, path=None):
    """Post alerts to ADVISOR_WEBHOOK_URL: timeout, one retry, never raises, always audited."""
    url = os.getenv("ADVISOR_WEBHOOK_URL")
    if not url or not messages:
        return None
    parts = urlsplit(url)
    # Webhook paths often contain secrets, so the audit keeps only scheme and host.
    outcome = dict(target=f"{parts.scheme}://{parts.hostname}", attempts=0, error=None)
    if not webhook_allowed(url):
        outcome.update(status="rejected", error="Host not in ADVISOR_WEBHOOK_ALLOWLIST")
        logging.warning("Webhook host %s is not allowed", parts.hostname)
    else:
        outcome["status"] = "failed"
        for attempt in (1, 2):
            outcome["attempts"] = attempt
            try:
                requests.post(
                    url, json={"alerts": messages}, timeout=10, allow_redirects=False
                ).raise_for_status()
                outcome.update(status="delivered", error=None)
                break
            except requests.RequestException as exc:
                outcome["error"] = type(exc).__name__
                logging.warning("Webhook attempt %s failed: %s", attempt, exc)
    try:
        with s.transaction(path) as conn:
            s.log(conn, "daily-advisor", "webhook", outcome["target"], None, None, outcome)
    except Exception:
        logging.exception("Could not audit the webhook delivery")
    return outcome


def run_daily(today=None, path=None, job=None):
    """Refresh every active season: fetch rain first, then one short transaction per season."""
    from . import jobs

    today = today or datetime.now(ZoneInfo("Asia/Tokyo")).date()
    with s.reader(path) as conn:
        active = [
            (row["id"], s.find(conn, s.fields, row["field_id"]))
            for row in conn.execute(
                s.seasons.select().where(s.seasons.c.year == today.year)
            ).mappings()
            if row["inputs"]["season_start"] <= str(today) <= row["inputs"]["season_end"]
        ]
    job = jobs.create("advisor", len(active), job, path)
    messages = []
    for sid, field in active:
        try:
            rain = rain_for(field, today)
            with s.transaction(path) as conn:
                messages.extend(record(conn, sid, today, rain)["alerts"])
            jobs.step(job, sid, None, path)
        except Exception as exc:
            logging.exception("Advisor failed for %s", sid)
            jobs.step(job, sid, exc, path)
    jobs.finish(job, path)
    notify(messages, path)
    return job


if __name__ == "__main__":
    run_daily()
