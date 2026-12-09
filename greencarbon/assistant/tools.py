"""Read-only assistant tools shared with the dashboard's calculation engine."""

from ..db import list_records
from ..models import load_config
from ..uncertainty import results


def list_fields():
    """List stored field records with their reporting year and input values."""
    return [f.model_dump(mode="json") for f in list_records()]


def _annual(year):
    return results(list_records(year=year), load_config())


def get_field_result(field_id: str, year: int):
    """Return a field's estimate, interval and eligibility reason."""
    return next(
        (r for r in _annual(year)["fields"] if r["field_id"] == field_id),
        {"error": "Field record missing"},
    )


def rank_fields(year: int, top_n: int):
    """Rank fields by descending methane reduction in t CO2e."""
    return sorted(_annual(year)["fields"], key=lambda r: -r["reduction_tco2e"])[
        : max(0, top_n)
    ]


def get_monthly_reduction(year: int, field_id: str = ""):
    """Return monthly t CO2e for a year, optionally for one field."""
    if field_id:
        r = get_field_result(field_id, year)
        return r.get("monthly", r)
    result = _annual(year)
    return result["monthly"] if result["fields"] else {"error": "No records for year"}


def get_total_reduction(year: int):
    """Return total annual t CO2e and its shared-factor interval."""
    result = _annual(year)
    if not result["fields"]:
        return {"error": "No records for year"}
    total = result["total"]
    return dict(
        year=year,
        **total,
        display="{reduction_tco2e:.3f} t CO2e ({low_tco2e:.3f}–{high_tco2e:.3f})".format(
            **total
        ),
    )


def explain_calculation(field_id: str, year: int):
    """Show formula substitutions, eligibility and the resulting field reduction."""
    records = [f for f in list_records(year=year) if f.field_id == field_id]
    if not records:
        return {"error": "Field record missing"}
    return explain_field(records[0])


def explain_field(f):
    field_id, year = f.field_id, f.year
    config = load_config()
    c = {k: v["value"] for k, v in config.items()}
    r = results([f], config)["fields"][0]
    return dict(
        **r,
        formula=[
            f"{c['baseline_method']}({f.past_drainage_days_y1}, {f.past_drainage_days_y2}) = {r['baseline_days']} days",
            f"{c['ef_c']} × {c['sf_w']} × {c['sf_o']} = {r['daily_ef']} kg CH4/ha/day",
            *[
                f"{r['daily_ef']} × {f.area_ha} × ({r['season_days']} − {r[k+'_days']}) = {r[k+'_ch4_kg']} kg CH4"
                for k in ("baseline", "project")
            ],
            f"Extension {r['extension_days']} days; threshold {c['eligibility_days']} days",
            (
                f"({r['baseline_ch4_kg']} − {r['project_ch4_kg']}) × {c['gwp_ch4']} / {c['kg_per_t']} = {r['reduction_tco2e']} t CO2e"
                if r["eligible"]
                else "Assigned 0 t CO2e: " + r["reason"]
            ),
        ],
    )
