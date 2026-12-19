import json, hashlib
from greencarbon.models import ROOT


def test_locked_benchmark():
    split = json.loads((ROOT / "research/split.json").read_text())
    lock = json.loads((ROOT / "research/sha256.json").read_text())
    assert (
        lock["split"]
        == hashlib.sha256((ROOT / "research/split.json").read_bytes()).hexdigest()
    )
    locations = [{n.split("_")[0] for n in rows} for rows in split.values()]
    assert sum(map(len, locations)) == len(set.union(*locations)) == 10
    data = json.loads((ROOT / "frontend/public/benchmark.json").read_text())
    assert (
        data["registry"]["version"]
        == hashlib.sha256((ROOT / "results/water.txt").read_bytes()).hexdigest()
    )
    assert (
        data["time"]["sha256"]
        == hashlib.sha256((ROOT / "results/japan.json").read_bytes()).hexdigest()
    )
    for r in data["models"].values():
        tn, fp, fn, tp = r["counts"]
        assert r["n"] == tn + fp + fn + tp
        assert r["f1"] == 2 * tp / (2 * tp + fp + fn)
