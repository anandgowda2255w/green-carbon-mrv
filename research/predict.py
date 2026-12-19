"""Apply the frozen model to a public chip with integrity checks and fallback."""

import hashlib, json, os, sys
import numpy as np
from .bench import OUT, flat, tile
from .fetch import SPLIT


def predict(x):
    reg = json.loads((OUT / "registry.json").read_text())
    weights = OUT / "water.txt"
    if os.getenv("WATER_MODEL", reg["model"]) == reg["model"]:
        try:
            if hashlib.sha256(weights.read_bytes()).hexdigest() != reg["version"]:
                raise ValueError("checksum")
            import lightgbm

            p = lightgbm.Booster(model_file=str(weights)).predict(x, num_threads=2)
            return reg["model"], p
        except (OSError, ImportError, ValueError, RuntimeError):
            pass
    return reg["fallback"], (x[:, 0] < -16).astype(float)


if __name__ == "__main__":
    name = sys.argv[1]
    if name not in sum(SPLIT.values(), []):
        raise ValueError("Unknown chip")
    a, y = tile(name)
    x = flat(a[None])[y.ravel() >= 0]
    if not len(x):
        raise ValueError("No valid samples")
    model, p = predict(x)
    stats = json.loads((OUT / "explain.json").read_text())
    shift = (x.mean(0) - stats["training_mean"]) / stats["training_sd"]
    print(
        dict(
            model=model,
            positive_fraction=float((p >= 0.5).mean()),
            review_fraction=float((abs(p - 0.5) < 0.1).mean()),
            mean_shift_sd=shift.tolist(),
        )
    )
