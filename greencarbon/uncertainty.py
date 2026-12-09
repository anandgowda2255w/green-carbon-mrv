"""A single pair of factor draws per run applies to every field."""

import numpy as np

from .calc import calculate


def sample(spec, rng, runs):
    low, mode, high = (spec[key] for key in ("low", "value", "high"))
    if not 0 < low <= mode <= high:
        raise ValueError("Factor ranges must be positive and ordered")
    if low == high:
        return np.full(runs, mode)
    return rng.triangular(low, mode, high, runs)


def results(fields, config):
    rng = np.random.default_rng(config["seed"]["value"])
    runs = config["runs"]["value"]
    factors = [
        sample(config[k], rng, runs) / config[k]["value"] for k in ("ef_c", "sf_w")
    ]
    scale = factors[0] * factors[1]
    low, high = np.percentile(
        scale,
        [config["interval_low_pct"]["value"], config["interval_high_pct"]["value"]],
    )

    def interval(central):
        return dict(low_tco2e=float(low * central), high_tco2e=float(high * central))

    rows, monthly = [], {}
    for field in fields:
        row = calculate(field, config)
        row.update(interval(row["reduction_tco2e"]))
        rows.append(row)
        for month, value in row["monthly"].items():
            monthly[month] = monthly.get(month, 0.0) + value
    total = sum(row["reduction_tco2e"] for row in rows)
    return dict(
        varying_factors=[
            k for k in ("ef_c", "sf_w") if config[k]["low"] != config[k]["high"]
        ],
        fields=rows,
        monthly=dict(sorted(monthly.items())),
        total=dict(reduction_tco2e=total, **interval(total)),
    )
