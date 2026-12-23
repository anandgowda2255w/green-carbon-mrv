"""Rules that keep a season's total honest: evidence, attempts, land, photos and approval."""

import io
import json

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from greencarbon import auth, satellite, serve, store as s
from greencarbon.api.main import app
from greencarbon.polygons import import_polygons
from greencarbon.seed import seed

PASSWORD = "correct horse battery"
FARMER = {"x-demo-user": "farmer-1"}
SID = "N-01:2026"


@pytest.fixture
def api(database):
    seed()
    auth._failures.clear()
    return TestClient(app)


def declare(api, action, day, sid=SID, headers=FARMER):
    return api.post(
        f"/mrv/season/{sid}/declaration", headers=headers, json=dict(action=action, day=day)
    )


def include_all_verified(api):
    fields = api.get("/mrv/workspace").json()["fields"]
    return [f["sid"] for f in fields if f["status"] == "verified"]


def test_farmers_never_see_the_satellite_dates(api):
    boss = api.get(f"/mrv/season/{SID}").json()
    assert boss["check"]["windows"] and any(e["kind"] == "satellite" for e in boss["evidence"])
    farmer = api.get(f"/mrv/season/{SID}", headers=FARMER).json()
    assert set(farmer["check"]) == {"status", "reason"}
    text = json.dumps(farmer) + json.dumps(api.get("/mrv/workspace", headers=FARMER).json()["fields"])
    assert "windows" not in text and "Detected dry" not in text and "bracket" not in text
    assert all(e["kind"] != "satellite" for e in farmer["evidence"])


def test_farmers_cannot_try_dates_until_they_match(api):
    for start, end in (("2026-06-20", "2026-07-01"), ("2026-06-21", "2026-07-02")):
        assert declare(api, "start", start).status_code == 200
        assert declare(api, "end", end).status_code == 200
    assert declare(api, "start", "2026-06-22").status_code == 409
    assert declare(api, "end", "2026-07-03").status_code == 409
    assert declare(api, "end", "2026-07-03", headers={}).status_code == 200  # aggregator


def test_future_dates_are_refused(api, monkeypatch):
    from datetime import datetime

    from greencarbon.api import platform

    class June(datetime):
        @classmethod
        def now(cls, tz=None):
            return cls(2026, 6, 20, tzinfo=tz)

    monkeypatch.setattr(platform, "datetime", June)
    assert declare(api, "start", "2026-06-21").status_code == 422
    assert declare(api, "start", "2026-06-20").status_code == 200


def test_only_included_fields_count_as_confirmed(api):
    ws = api.get("/mrv/workspace").json()
    first = next(f for f in ws["fields"] if f["sid"] == SID)
    assert ws["confirmed_fields"] == 1
    assert ws["confirmed"]["reduction_tco2e"] == pytest.approx(first["estimate"]["reduction_tco2e"])
    assert ws["confirmed"]["reduction_tco2e"] < ws["total"]["reduction_tco2e"]
    other = next(sid for sid in include_all_verified(api) if sid != SID)
    assert api.post(f"/mrv/season/{other}/include").status_code == 200
    assert api.get("/mrv/workspace").json()["confirmed_fields"] == 2


def test_the_same_land_cannot_count_twice(api):
    other = next(sid for sid in include_all_verified(api) if sid != SID)
    with s.transaction() as conn:
        first = s.find(conn, s.fields, "N-01")
        conn.execute(
            s.fields.update()
            .where(s.fields.c.id == other.split(":")[0])
            .values(geometry=first["geometry"])
        )
        season = s.find(conn, s.seasons, other)
        area = s.find(conn, s.seasons, SID)["inputs"]["area_ha"]
        conn.execute(
            s.seasons.update()
            .where(s.seasons.c.id == other)
            .values(inputs=season["inputs"] | dict(area_ha=area))
        )
    reply = api.post(f"/mrv/season/{other}/include")
    assert reply.status_code == 409 and "overlaps N-01" in reply.json()["detail"]


def test_an_inflated_area_is_refused(api):
    other = next(sid for sid in include_all_verified(api) if sid != SID)
    with s.transaction() as conn:
        inputs = s.find(conn, s.seasons, other)["inputs"]
        conn.execute(
            s.seasons.update()
            .where(s.seasons.c.id == other)
            .values(inputs=inputs | dict(area_ha=inputs["area_ha"] * 3))
        )
    reply = api.post(f"/mrv/season/{other}/include")
    assert reply.status_code == 409 and "does not match" in reply.json()["detail"]


def test_a_photo_serves_one_field_only(api, tmp_path, monkeypatch):
    monkeypatch.setenv("PHOTO_DIR", str(tmp_path))
    buf = io.BytesIO()
    Image.new("RGB", (40, 40), "green").save(buf, "JPEG")

    def send(sid):
        return api.post(f"/mrv/season/{sid}/photo", files={"file": ("a.jpg", buf.getvalue())})

    assert send(SID).status_code == 200
    assert send(SID).status_code == 200  # a retry of the same upload is fine
    assert send("N-02:2026").status_code == 409


def test_a_second_person_approves(database, monkeypatch):
    monkeypatch.delenv("DEMO_AUTH", raising=False)
    monkeypatch.setenv("AUTH_SECRET", "x" * 40)
    auth._failures.clear()
    seed()
    api = TestClient(app)
    with s.transaction() as conn:
        for name in ("alice", "bob"):
            auth.add_user(conn, name, "aggregator", PASSWORD)

    def sign_in(name):
        body = dict(username=name, password=PASSWORD)
        return {"Authorization": "Bearer " + api.post("/auth/login", json=body).json()["token"]}

    alice, bob = sign_in("alice"), sign_in("bob")
    url = "/mrv/review?project=niigata-demo&year=2026"
    draft = api.post(url, headers=alice).json()
    approve = f"/mrv/review/{draft['id']}/approved"
    assert api.post(approve, headers=alice).status_code == 403
    assert api.post(approve, headers=bob).json()["reviewer"] == "bob"

    # A password reset signs out older sessions
    with s.transaction() as conn:
        auth.add_user(conn, "alice", "aggregator", PASSWORD + "!")
    assert api.get("/auth/me", headers=alice).status_code == 401
    assert api.get("/auth/me", headers=bob).status_code == 200


def test_nothing_confirmed_means_nothing_to_approve(api):
    with s.transaction() as conn:
        check = s.find(conn, s.checks, SID)["payload"]
        s.change(conn, s.checks, SID, SID, check | {"included": False}, "test")
    draft = api.post("/mrv/review?project=niigata-demo&year=2026").json()
    assert api.post(f"/mrv/review/{draft['id']}/approved").status_code == 409
    assert api.post(f"/mrv/review/{draft['id']}/rejected").status_code == 200


def test_a_stranger_cannot_lock_someone_out(database):
    auth._failures.clear()
    with s.transaction() as conn:
        auth.add_user(conn, "alice", "aggregator", PASSWORD)
    for _ in range(auth.MAX_FAILURES):
        assert auth.authenticate("alice", "wrong", "203.0.113.9") is None
    assert auth.authenticate("alice", PASSWORD, "203.0.113.9") is None
    assert auth.authenticate("alice", PASSWORD, "198.51.100.7") == "alice"


def test_real_installations_need_their_own_secrets(monkeypatch):
    serve.check_settings()  # demo mode is on in tests
    monkeypatch.delenv("DEMO_AUTH")
    monkeypatch.delenv("AUTH_SECRET", raising=False)
    with pytest.raises(SystemExit, match="AUTH_SECRET"):
        serve.check_settings()
    monkeypatch.setenv("AUTH_SECRET", "x" * 40)
    monkeypatch.setenv("DATABASE_URL", "postgresql://mrv:mrv-local-only@db/x")
    with pytest.raises(SystemExit, match="POSTGRES_PASSWORD"):
        serve.check_settings()


def boundary_file(tmp_path, ident, geometry):
    file = tmp_path / "boundary.geojson"
    feature = {"properties": {"field_id": ident}, "geometry": geometry}
    file.write_text(json.dumps({"features": [feature]}))
    return file


def geometry_of(ident):
    with s.reader() as conn:
        return s.find(conn, s.fields, ident)["geometry"]


REVIEW = "/mrv/review?project=niigata-demo&year=2026"


def test_a_new_boundary_withdraws_the_decision_and_pending_reports(api, tmp_path):
    other = "N-06:2026"
    assert api.post(f"/mrv/season/{other}/include").status_code == 200
    before = api.get("/mrv/workspace").json()
    assert before["confirmed_fields"] == 2
    draft = api.post(REVIEW).json()

    assert import_polygons(boundary_file(tmp_path, "N-06", geometry_of("N-01"))) == 1
    after = api.get("/mrv/workspace").json()
    first = next(f for f in after["fields"] if f["sid"] == SID)
    changed = next(f for f in after["fields"] if f["sid"] == other)
    assert after["confirmed_fields"] == 1
    assert after["confirmed"]["reduction_tco2e"] == pytest.approx(first["estimate"]["reduction_tco2e"])
    assert changed["status"] == "insufficient" and "boundary changed" in changed["reason"]
    assert api.post(f"/mrv/review/{draft['id']}/approved").status_code == 409

    # Both seasons lose their decision, and the history says what the land was before
    for sid in (other, "N-06:2025"):
        detail = api.get(f"/mrv/season/{sid}").json()
        assert not detail["check"].get("included")
        entry = next(a for a in detail["audit"] if a["entity"] == "fields")
        assert entry["before"]["geometry"] != entry["after"]["geometry"]

    # Counting it again takes a new check and a new decision, and this land is taken
    satellite.recheck(other, "aggregator")
    refused = api.post(f"/mrv/season/{other}/include")
    assert refused.status_code == 409
    assert api.get("/mrv/workspace").json()["confirmed_fields"] == 1


def test_the_same_boundary_again_changes_nothing(api, tmp_path):
    draft = api.post(REVIEW).json()
    geometry = geometry_of("N-01")
    ring = geometry["coordinates"][0][:-1]
    turned = [*ring[2:], *ring[:2]]  # the same square, listed from another corner
    same = {"type": "Polygon", "coordinates": [[*turned, turned[0]]]}
    assert import_polygons(boundary_file(tmp_path, "N-01", same)) == 1
    assert api.get("/mrv/workspace").json()["confirmed_fields"] == 1
    assert api.post(f"/mrv/review/{draft['id']}/approved").status_code == 200


def test_an_approved_report_stays_in_the_history(api, tmp_path):
    draft = api.post(REVIEW).json()
    assert api.post(f"/mrv/review/{draft['id']}/approved").status_code == 200
    import_polygons(boundary_file(tmp_path, "N-01", geometry_of("N-02")))
    with s.reader() as conn:
        assert s.find(conn, s.reviews, draft["id"])["payload"]["status"] == "approved"
    assert api.get("/mrv/workspace").json()["confirmed_fields"] == 0


def test_scenes_of_the_old_land_are_not_recorded_for_the_new(api, tmp_path, monkeypatch):
    real = satellite.scenes_for
    target = geometry_of("N-02")

    def import_meanwhile(field, season):
        scenes = real(field, season)
        import_polygons(boundary_file(tmp_path, "N-01", target))
        return scenes

    monkeypatch.setattr(satellite, "scenes_for", import_meanwhile)
    with pytest.raises(satellite.BoundaryChanged):
        satellite.recheck(SID, "aggregator")
    assert api.get(f"/mrv/season/{SID}").json()["check"]["status"] == "insufficient"


def test_photos_are_compared_with_the_new_boundary(api, tmp_path):
    with s.transaction() as conn:
        field = s.find(conn, s.fields, "N-01")
        photo = dict(point=[field["lon"], field["lat"]], date="2026-06-20", assessment="consistent", sha256="x")
        s.change(conn, s.evidence, "p1", SID, photo, "test", kind="photo")
    import_polygons(boundary_file(tmp_path, "N-01", geometry_of("N-20")))
    with s.reader() as conn:
        assert s.find(conn, s.evidence, "p1")["payload"]["assessment"] == "conflict"
