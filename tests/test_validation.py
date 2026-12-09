import csv
import io

import pytest

from greencarbon.db import import_csv, list_records
from greencarbon.validation import validate


@pytest.mark.parametrize(
    "changes,field",
    [
        ({"farmer_name": " "}, "farmer_name"),
        ({"area_ha": 0}, "area_ha"),
        ({"area_ha": 101}, "area_ha"),
        ({"lat": 50}, "lat"),
        ({"lon": 0}, "lon"),
        ({"drainage_end": "2025-06-01"}, "drainage_end"),
        ({"drainage_start": "2025-04-30"}, "drainage_start"),
        ({"season_start": "2025-02-01"}, "season_start"),
        ({"season_end": "2025-06-01", "drainage_start": "2025-05-01"}, "drainage_end"),
        ({"past_drainage_days_y1": ""}, "past_drainage_days_y1"),
        ({"past_drainage_days_y2": -1}, "past_drainage_days_y2"),
        ({"lat": "nan"}, "lat"),
        ({"year": "abc"}, "year"),
    ],
)
def test_rules(row, config, changes, field):
    assert validate(row, 2, config)[1] == []
    errors = validate(row | changes, 7, config)[1]
    assert any(e["row"] == 7 and e["field"] == field and e["message"] for e in errors)


def test_partial_import_and_duplicates(tmp_path, row, config):
    buf = io.StringIO()
    writer = csv.DictWriter(buf, row)
    writer.writeheader()
    writer.writerows([row, row, row | {"area_ha": -1}])
    db = tmp_path / "test.db"
    result = import_csv(buf.getvalue().encode(), config, db)
    assert result["saved"] == 1
    assert [e["row"] for e in result["errors"]] == [3, 4]
    assert len(list_records(db)) == 1
    assert import_csv(buf.getvalue().encode(), config, db)["saved"] == 0


@pytest.mark.parametrize("bad", [b"", b"\xff", b"x,y\n1,2"])
def test_bad_file(tmp_path, config, bad):
    assert import_csv(bad, config, tmp_path / "bad.db")["errors"]


def test_malformed_trailing_record_keeps_valid_row(row, tmp_path, config):
    buf = io.StringIO()
    writer = csv.DictWriter(buf, row)
    writer.writeheader()
    writer.writerow(row)
    result = import_csv(
        (buf.getvalue() + '"unterminated').encode(), config, tmp_path / "demo.db"
    )
    assert result["saved"] == 1
    assert result["errors"][0]["row"] == 3
