import pytest

from greencarbon.calc import calculate
from greencarbon.models import Field
from greencarbon.uncertainty import results


@pytest.fixture
def factors():
    values = dict(
        ef_c=1.30,
        sf_w=1.0,
        sf_o=1.0,
        gwp_ch4=28,
        kg_per_t=1000,
        eligibility_days=7,
        baseline_method="average",
        seed=42,
        runs=1000,
    )
    config = {k: {"value": v} for k, v in values.items()}
    config["ef_c"].update(low=1.1, high=1.6)
    config["sf_w"].update(low=0.9, high=1.1)
    config["interval_low_pct"] = dict(value=2.5)
    config["interval_high_pct"] = dict(value=97.5)
    return config


def paddy(row, **changes):
    return Field.model_validate(
        row
        | dict(
            area_ha=2,
            drainage_start="2025-06-20",
            drainage_end="2025-07-03",
            past_drainage_days_y1=7,
            past_drainage_days_y2=7,
        )
        | changes
    )


@pytest.mark.parametrize(
    "changes,kg,tonnes",
    [
        ({}, 18.2, 0.5096),
        ({"area_ha": 4}, 36.4, 1.0192),
        ({"drainage_end": "2025-07-02"}, 0, 0),
        ({"drainage_end": "2025-06-26"}, 0, 0),
        ({"past_drainage_days_y2": 6}, 19.5, 0.546),
        ({"drainage_end": "2025-06-24"}, 0, 0),
    ],
)
def test_examples(row, factors, changes, kg, tonnes):
    r = calculate(paddy(row, **changes), factors)
    assert r["reduction_ch4_kg"] == pytest.approx(kg)
    assert r["reduction_tco2e"] == pytest.approx(tonnes)
    assert bool(r["reason"]) == (kg == 0)


def test_month_boundary(row, factors):
    assert calculate(paddy(row), factors)["monthly"] == pytest.approx(
        {"2025-06": 0.2912, "2025-07": 0.2184}
    )
    field = paddy(row, past_drainage_days_y1=6)
    assert calculate(field, factors)["monthly"]["2025-06"] == pytest.approx(0.3276)
    factors["baseline_method"]["value"] = "maximum"
    assert calculate(field, factors)["baseline_days"] == 7


def test_uncertainty(row, factors):
    fields = [paddy(row), paddy(row, field_id="other", area_ha=4)]
    first = results(fields, factors)
    assert first == results(fields, factors)
    total = first["total"]
    assert total["low_tco2e"] < total["reduction_tco2e"] < total["high_tco2e"]
    for key in total:
        assert total[key] == pytest.approx(3 * first["fields"][0][key])
    for key in ["ef_c", "sf_w"]:
        factors[key].update(low=factors[key]["value"], high=factors[key]["value"])
    assert len(set(results(fields, factors)["total"].values())) == 1
