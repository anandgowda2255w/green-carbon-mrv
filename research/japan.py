"""Fixed grid of public observation points, no farmer or parcel inputs."""

import json, math, subprocess
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

BASE = "https://planetarycomputer.microsoft.com/api/"


def read(url):
    return json.loads(
        subprocess.check_output(
            ["curl", "-fsSL", "--max-time", "22", "--retry", "1", BASE + url]
        )
    )


def point(pair):
    i, item = pair
    x = round(139.025 + i * 0.02, 3)
    try:
        a, b = read(
            f"data/v1/item/point/{x},37.805?collection=sentinel-1-rtc&item={item}&assets=vv&assets=vh"
        )["values"]
        return [x, item, round(10 * math.log10(a), 4), round(10 * math.log10(b), 4)]
    except (ValueError, KeyError, TypeError, subprocess.CalledProcessError):
        return None


if __name__ == "__main__":
    scenes = read(
        "stac/v1/search?collections=sentinel-1-rtc&bbox=139.10,37.80,139.11,37.81&datetime=2024-05-01/2024-09-30&limit=50"
    )["features"]
    ids = sorted(
        s["id"] for s in scenes if s["properties"]["sat:relative_orbit"] == 119
    )
    with ThreadPoolExecutor(5) as pool:
        rows = list(
            filter(None, pool.map(point, [(i, item) for i in range(9) for item in ids]))
        )
    print(len(rows))
    if len(rows) > 70:
        Path("results/japan.json").write_text(json.dumps(rows, indent=2))
