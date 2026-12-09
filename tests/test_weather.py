from datetime import date
from greencarbon.weather import advice, daily


def test_advisor(config, row):
    today = date(2025, 6, 17)
    rain = daily(37, 138, today, True)
    result = advice(row, row, rain, today, config)
    assert result["days"] == 0 and result["eligible_date"] == "2025-07-01"
    assert {r["code"] for r in result["alerts"]} == {"start", "short", "rain"}
    assert advice(row, row, [], date(2025, 6, 20), config)["days"] == 3
