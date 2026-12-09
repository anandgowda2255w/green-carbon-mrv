"""Simplified educational estimate, not the official J-Credit calculation."""

from datetime import timedelta
from statistics import mean


def calculate(field, config):
    c = {key: spec["value"] for key, spec in config.items()}
    previous = (field.past_drainage_days_y1, field.past_drainage_days_y2)
    baseline = {"average": mean, "maximum": max}[c["baseline_method"]](previous)
    project = (field.drainage_end - field.drainage_start).days + 1
    season = (field.season_end - field.season_start).days + 1
    extension = project - baseline
    eligible = extension > 0 and extension >= c["eligibility_days"]
    daily = c["ef_c"] * c["sf_w"] * c["sf_o"]
    baseline_kg = daily * field.area_ha * (season - baseline)
    project_kg = daily * field.area_ha * (season - project)
    reduction_kg = baseline_kg - project_kg if eligible else 0.0
    central = reduction_kg * c["gwp_ch4"] / c["kg_per_t"]
    monthly = {}
    if eligible:
        for offset in range(int(baseline), project):
            weight = min(1.0, offset + 1 - baseline)
            month = (field.drainage_start + timedelta(days=offset)).strftime("%Y-%m")
            monthly[month] = monthly.get(month, 0.0) + central * weight / extension
    return dict(
        field_id=field.field_id,
        year=field.year,
        area_ha=field.area_ha,
        season_days=season,
        baseline_days=baseline,
        project_days=project,
        extension_days=extension,
        eligible=eligible,
        reason=(
            ""
            if eligible
            else f"Extension {extension:g} days below required positive extension of {c['eligibility_days']} days"
        ),
        daily_ef=daily,
        baseline_ch4_kg=baseline_kg,
        project_ch4_kg=project_kg,
        reduction_ch4_kg=reduction_kg,
        reduction_tco2e=central,
        monthly=monthly,
    )
