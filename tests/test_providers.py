"""Live adapter boundaries exercised with local rasters and mocked services."""

from datetime import date, datetime, timezone
from types import SimpleNamespace as Obj
from unittest.mock import Mock

import numpy as np
import pytest
import rasterio
from rasterio.transform import from_origin
from shapely.geometry import mapping, box
from greencarbon.satellite import live_scenes
from greencarbon.weather import daily


def test_stac_geometry_and_cache(tmp_path, monkeypatch):
    import planetary_computer
    from pystac_client import Client

    assets = {}
    for band, value in [("vv", 0.1), ("vh", 0.01)]:
        path = tmp_path / (band + ".tif")
        with rasterio.open(
            path,
            "w",
            driver="GTiff",
            width=4,
            height=4,
            count=1,
            dtype="float32",
            crs="EPSG:4326",
            transform=from_origin(138, 38, 0.001, 0.001),
            nodata=0,
        ) as dst:
            pixels = np.full((4, 4), value, dtype=np.float32)
            pixels[0, 0] = 0
            dst.write(pixels, 1)
        assets[band] = Obj(href=str(path))
    client = Mock()
    client.search.return_value.items.return_value = [
        Obj(
            id="synthetic-scene",
            assets=assets,
            properties={"sat:orbit_state": "ascending", "sat:relative_orbit": 39},
            datetime=datetime(2026, 6, 18, tzinfo=timezone.utc),
        )
    ]
    monkeypatch.setattr(Client, "open", lambda *_: client)
    monkeypatch.setattr(planetary_computer, "sign", lambda path: path)
    geom = mapping(box(138, 37.996, 138.004, 38))
    args = (geom, "2026-05-01", "2026-09-30", tmp_path / "cache")
    row = live_scenes(*args)[0]
    assert (
        row["pixels"] == 15
        and row["vv"] == pytest.approx(-10)
        and row["vh"] == pytest.approx(-20)
        and row["orbit"] == "ascending-39"
    )
    assert live_scenes(*args)[0] == row
    client.search.assert_called_once()


def test_weather_cache(tmp_path, monkeypatch):
    response = Mock()
    response.json.return_value = {
        "daily": {"time": ["2026-06-19"], "precipitation_sum": [22]}
    }
    fetch = Mock(return_value=response)
    monkeypatch.setattr("greencarbon.weather.requests.get", fetch)
    args = (37.5, 138.9, date(2026, 6, 18))
    assert daily(*args, cache=tmp_path)[0]["rain_mm"] == 22
    daily(*args, cache=tmp_path)
    fetch.assert_called_once()
