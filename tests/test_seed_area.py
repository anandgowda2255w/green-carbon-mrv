from math import cos, radians

from shapely.geometry import shape
from greencarbon.seed import footprint


def test_demo_footprints_match_declared_area():
    for i in range(20):
        area = round(1.2 + i * 0.11, 2)
        lat = 37.78 + (i // 5) * 0.006
        polygon = shape(footprint(138.92, lat, area))
        measured_ha = polygon.area * radians(1) ** 2 * 6_371_000 ** 2 * cos(radians(lat)) / 10_000
        assert abs(measured_ha / area - 1) < 0.01
