from pydantic import ValidationError

from .models import Field


def validate(raw, row, config):
    errors = []

    def issue(field, message):
        errors.append(dict(row=row, field=field, message=message))

    try:
        field = Field.model_validate(raw)
    except ValidationError as exc:
        for error in exc.errors():
            issue(".".join(map(str, error["loc"])), error["msg"])
        return None, errors

    if field.area_ha > config["max_area"]["value"]:
        issue("area_ha", "Area exceeds the configured maximum")
    for name, key in [("lat", "latitude"), ("lon", "longitude")]:
        if not config[key]["low"] <= getattr(field, name) <= config[key]["high"]:
            issue(name, "Outside the Japan screening rectangle")
    for name in ["season_start", "season_end"]:
        day = getattr(field, name)
        if day.year != field.year or not (
            config["season_open"]["value"]
            <= day.strftime("%m-%d")
            <= config["season_close"]["value"]
        ):
            issue(name, "Outside the configured season window or reporting year")
    season = (field.season_end - field.season_start).days + 1
    drainage = (field.drainage_end - field.drainage_start).days + 1
    if season <= 0:
        issue("season_end", "Season ends before it starts")
    if drainage <= 0:
        issue("drainage_end", "Drainage ends before it starts")
    if (
        field.drainage_start < field.season_start
        or field.drainage_end > field.season_end
    ):
        issue("drainage_start", "Drainage must fall within the season")
    if drainage > season:
        issue("drainage_end", "Drainage days exceed season days")
    for name in ["past_drainage_days_y1", "past_drainage_days_y2"]:
        if getattr(field, name) > season:
            issue(name, "Past drainage exceeds the modeled season length")
    return (None if errors else field), errors
