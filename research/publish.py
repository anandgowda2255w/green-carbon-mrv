"""Create the public demo payload from measured results only."""

import json, hashlib
from pathlib import Path
from .bench import OUT


def read(name):
    return json.loads((OUT / (name + ".json")).read_text())


def publish():
    test = read("test")
    test["U-Net"] = read("unet")
    manifest = dict(
        version=hashlib.sha256((OUT / "water.txt").read_bytes()).hexdigest(),
        model="LightGBM",
        task="GRD water pixels only",
        fallback="VV < −16 dB",
    )
    (OUT / "registry.json").write_text(json.dumps(manifest, indent=2))
    data = dict(
        models=test,
        shap=read("explain"),
        scene=read("preview")["scene"],
        time=read("temporal"),
        series=[r for r in read("japan") if r[0] == 139.105],
        registry=manifest,
    )
    Path("frontend/public/benchmark.json").write_text(
        json.dumps(data, ensure_ascii=False)
    )


if __name__ == "__main__":
    publish()
