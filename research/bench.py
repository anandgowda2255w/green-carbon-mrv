"""Spatially held-out water detection. All models see the same centre pixels."""

from .fetch import DATA, SPLIT, main as verify
import json, time
from pathlib import Path
import numpy as np
import rasterio
from scipy.ndimage import uniform_filter

OUT = Path("results")
FEATURES = ["VV", "VH", "VV−VH", "VV mean", "VH mean", "VV SD"]


def tile(i):
    with (
        rasterio.open(DATA / f"{i}_S1Hand.tif") as a,
        rasterio.open(DATA / f"{i}_LabelHand.tif") as b,
    ):
        assert a.crs == b.crs and a.transform.almost_equals(b.transform)
        raw = a.read()
        y = b.read(1).astype("int64")
    valid = np.isfinite(raw).all(0) & (raw > -100).all(0) & (raw < 60).all(0)
    y[~valid] = -1
    v, h = np.where(valid, raw, -20)

    def avg(x):
        return uniform_filter(x, 9)

    x = np.stack(
        [v, h, v - h, avg(v), avg(h), np.sqrt(np.maximum(0, avg(v * v) - avg(v) ** 2))]
    )
    return x[:, 2::4, 2::4].copy(), y[2::4, 2::4].copy()


def dataset(s):
    rows = [tile(i) for i in SPLIT[s]]
    return tuple(np.stack(a) for a in zip(*rows))


def metrics(y, p):
    ok = y >= 0
    y = y[ok]
    p = p[ok]
    tn, fp, fn, tp = map(int, np.bincount(y * 2 + (p >= 0.5), minlength=4))
    return dict(
        n=len(y),
        precision=tp / max(tp + fp, 1),
        recall=tp / max(tp + fn, 1),
        f1=2 * tp / max(2 * tp + fp + fn, 1),
        iou=tp / max(tp + fp + fn, 1),
        brier=float(np.mean((p - y) ** 2)) if len(y) else None,
        counts=[tn, fp, fn, tp],
    )


def score(split, y, p, seconds):
    names = np.array([i.split("_")[0] for i in SPLIT[split]])
    return dict(
        **metrics(y, p),
        seconds=seconds,
        regions={r: metrics(y[names == r], p[names == r]) for r in sorted(set(names))},
    )


def save(name, obj):
    (OUT / (name + ".json")).write_text(
        json.dumps(obj, indent=2, ensure_ascii=False, allow_nan=False)
    )


def flat(x):
    return x.transpose(0, 2, 3, 1).reshape(-1, 6)


def run():
    from sklearn.ensemble import RandomForestClassifier
    from lightgbm import LGBMClassifier

    verify()
    x, y = dataset("train")
    ids = np.flatnonzero(y.ravel() >= 0)
    ids = np.random.default_rng(42).choice(ids, min(80000, len(ids)), replace=False)
    X = flat(x)[ids]
    Y = y.ravel()[ids]
    models = {
        "VV < −16 dB": None,
        "Random Forest": RandomForestClassifier(
            n_estimators=48, max_depth=10, n_jobs=2, random_state=42
        ),
        "LightGBM": LGBMClassifier(
            n_estimators=80, num_leaves=15, random_state=42, n_jobs=2, verbosity=-1
        ),
    }
    fits = {}
    for name, m in models.items():
        t = time.perf_counter()
        if m is not None:
            m.fit(X, Y)
        fits[name] = time.perf_counter() - t
    booster = models["LightGBM"].booster_
    booster.save_model("results/water.txt")
    for s in ["validation", "test"]:
        a, b = dataset(s)
        A = flat(a)
        report = {}
        for name, m in models.items():
            t = time.perf_counter()
            p = (
                (A[:, 0] < -16).astype(float)
                if m is None
                else booster.predict(A, num_threads=2)
                if name == "LightGBM"
                else m.predict_proba(A)[:, 1]
            ).reshape(b.shape)
            report[name] = dict(
                **score(s, b, p, time.perf_counter() - t), fit_seconds=fits[name]
            )
            print(s, name, report[name]["f1"], flush=True)
        save(s, report)
        if s == "validation":
            save(
                "selection",
                {"by_validation_f1": max(report, key=lambda k: report[k]["f1"])},
            )
        else:
            ok = np.flatnonzero(b.ravel() >= 0)[::20]
            contrib = booster.predict(A[ok], pred_contrib=True, num_threads=2)
            k = int(np.argmax(np.abs(contrib[:, :-1]).sum(1)))
            save(
                "explain",
                dict(
                    features=FEATURES,
                    global_shap=np.abs(contrib[:, :-1]).mean(0).tolist(),
                    local=contrib[k].tolist(),
                    values=A[ok[k]].tolist(),
                    index=int(ok[k]),
                    training_mean=X.mean(0).tolist(),
                    training_sd=X.std(0).tolist(),
                    shift=((A[ok].mean(0) - X.mean(0)) / X.std(0)).tolist(),
                ),
            )
            from PIL import Image

            j = int(np.argmax((b == 1).sum((1, 2))))
            for name, img in [
                ("radar", np.clip((a[j, 0] + 30) / 30, 0, 1)),
                ("labels", b[j]),
                ("water", p[j]),
            ]:
                rgb = np.repeat((img.clip(0, 1) * 255).astype("uint8")[..., None], 3, 2)
                if name != "radar":
                    rgb = (
                        np.array([20, 38, 52])
                        + (np.array([46, 217, 190]) - np.array([20, 38, 52]))
                        * img[..., None]
                    ).astype("uint8")
                    rgb[b[j] < 0] = [151, 151, 151]
                Image.fromarray(rgb).save("frontend/public/" + name + ".png")
            save("preview", {"scene": SPLIT[s][j]})


if __name__ == "__main__":
    run()
