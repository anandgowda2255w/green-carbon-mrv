from datetime import date
from pathlib import Path

import yaml
from pydantic import BaseModel, ConfigDict, Field as Column

ROOT = Path(__file__).resolve().parents[1]


from functools import lru_cache
from copy import deepcopy


def load_config():
    return deepcopy(_config((ROOT / "config/constants.yaml").stat().st_mtime_ns))


@lru_cache(maxsize=1)
def _config(modified):
    with (ROOT / "config/constants.yaml").open(encoding="utf-8") as source:
        return yaml.safe_load(source)


class Field(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, allow_inf_nan=False)
    field_id: str = Column(min_length=1)
    farmer_name: str = Column(min_length=1)
    prefecture: str = Column(min_length=1)
    lat: float
    lon: float
    area_ha: float = Column(gt=0)
    year: int = Column(ge=1, le=9999)
    season_start: date
    season_end: date
    drainage_start: date
    drainage_end: date
    past_drainage_days_y1: int = Column(ge=0)
    past_drainage_days_y2: int = Column(ge=0)
