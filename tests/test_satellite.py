from datetime import date
from greencarbon.satellite import detect, synthetic_scenes, recheck
from greencarbon.seed import seed
from greencarbon import store as s


def test_brackets_and_pixels(config):
    rows = synthetic_scenes("N-01", date(2025, 6, 18))
    scenes, result = detect(rows, "2025-06-18", "2025-07-03", config)
    assert [r["flooded"] for r in scenes] == [True, False, False, False, True]
    assert result["status"] == "verified"
    assert result["windows"][0]["start_bracket"] == ["2025-06-14", "2025-06-20"]
    assert detect(rows, "2025-06-12", "2025-07-03", config)[1]["status"] == "unconfirmed"
    bad = synthetic_scenes("N-03", date(2025, 6, 18))
    scenes, result = detect(bad, "2025-06-18", "2025-07-03", config)
    assert result["status"] == "insufficient" and scenes[-1]["reason"]


def test_recheck_auditable(tmp_path):
    db = tmp_path / "demo.db"
    seed(db)
    assert recheck("N-02:2025", "test", db)["status"] == "suspicious"
    with s.reader(db) as conn:
        a = len(conn.execute(s.audit.select()).all())
    recheck("N-02:2025", "test", db)
    with s.reader(db) as conn:
        assert len(conn.execute(s.audit.select()).all()) == a


WET, DRY = -21, -12  # VV dB either side of the -16 dB threshold


def scenes(*rows, orbit="descending-46"):
    """rows: (day in June/July as "MM-DD", vv, pixels)."""
    return [
        dict(
            date="2026-" + day,
            vv=vv,
            vh=vv - 6,
            pixels=pixels,
            orbit=orbit,
            scene=f"{orbit}-{day}",
            source="test",
        )
        for day, vv, pixels in rows
    ]


def test_reflooding_after_drainage(config):
    rows = scenes(
        ("06-10", WET, 20),
        ("06-16", DRY, 20),
        ("06-22", DRY, 20),
        ("06-28", WET, 20),  # field re-flooded
        ("07-04", DRY, 20),
        ("07-10", WET, 20),
    )
    _, first = detect(rows, "2026-06-12", "2026-06-25", config)
    assert first["status"] == "verified" and len(first["windows"]) == 2
    _, spanning = detect(rows, "2026-06-12", "2026-07-08", config)
    assert spanning["status"] == "suspicious"


def test_single_dry_scene_forms_a_window(config):
    rows = scenes(("06-10", WET, 20), ("06-16", DRY, 20), ("06-22", WET, 20))
    _, result = detect(rows, "2026-06-12", "2026-06-20", config)
    assert result["windows"][0]["start"] == result["windows"][0]["end"] == "2026-06-16"
    assert result["status"] == "verified"


def test_declaration_exactly_on_bracket_dates(config):
    rows = scenes(
        ("06-10", WET, 20), ("06-16", DRY, 20), ("06-22", DRY, 20), ("06-28", WET, 20)
    )
    for start, end in [
        ("2026-06-10", "2026-06-22"),  # start on the wet bracket edge
        ("2026-06-16", "2026-06-28"),  # start on first dry, end on the wet edge
    ]:
        assert detect(rows, start, end, config)[1]["status"] == "verified"
    assert detect(rows, "2026-06-09", "2026-06-22", config)[1]["status"] == "unconfirmed"


def test_mixed_orbits_use_the_orbit_with_most_valid_scenes(config):
    ascending = scenes(
        ("06-10", WET, 20),
        ("06-16", DRY, 20),
        ("06-22", DRY, 20),
        ("06-28", WET, 20),
        orbit="ascending-39",
    )
    # A different viewing geometry reads the drained field as wet.
    descending = scenes(("06-13", WET, 20), ("06-19", WET, 20), orbit="descending-46")
    rows, result = detect(ascending + descending, "2026-06-12", "2026-06-25", config)
    assert result["orbit"] == "ascending-39" and result["status"] == "verified"
    unused = [r for r in rows if r["orbit"] == "descending-46"]
    assert all(r["reason"] == "Other orbit, not used for detection" for r in unused)


def test_scene_with_too_few_pixels_inside_the_window_is_ignored(config):
    rows = scenes(
        ("06-10", WET, 20),
        ("06-16", DRY, 20),
        ("06-19", WET, 2),  # too few pixels: must not count as re-flooding
        ("06-22", DRY, 20),
        ("06-28", WET, 20),
    )
    checked, result = detect(rows, "2026-06-12", "2026-06-25", config)
    assert result["status"] == "verified"
    low = next(r for r in checked if r["date"] == "2026-06-19")
    assert low["flooded"] is None and low["reason"] == "Too few paired valid pixels"


def test_unconfirmed_states_the_gap(config):
    rows = scenes(
        ("06-14", WET, 20),
        ("06-20", DRY, 20),
        ("06-26", DRY, 20),
        ("06-29", DRY, 20),
        ("07-08", WET, 20),
    )
    _, result = detect(rows, "2026-06-12", "2026-07-03", config)
    assert result["status"] == "unconfirmed"
    assert result["reason"] == "Detected dry window 06-20 to 06-29; declared 06-12 to 07-03"
    dry = scenes(("06-14", DRY, 20), ("06-20", DRY, 20), ("06-26", DRY, 20))
    _, result = detect(dry, "2026-06-12", "2026-07-03", config)
    assert result["status"] == "unconfirmed"
    assert result["reason"].startswith("No dry window detected")


def test_insufficient_only_for_too_few_valid_scenes(config):
    rows = scenes(("06-10", WET, 20), ("06-16", DRY, 20), ("06-22", WET, 3))
    _, result = detect(rows, "2026-06-12", "2026-06-20", config)
    assert result["status"] == "insufficient" and result["reason"].startswith("2 valid")


def test_synthetic_fixtures_cover_every_status(config):
    found = {
        detect(synthetic_scenes(f"N-{i:02d}", date(2026, 6, 18)), "2026-06-18", "2026-07-03", config)[1]["status"]
        for i in range(1, 6)
    }
    assert found == {"verified", "suspicious", "insufficient", "unconfirmed"}
