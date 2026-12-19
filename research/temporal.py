"""One acquisition ahead at unseen grid points. Proxy target only."""

import json, hashlib
import numpy as np
import torch
from torch import nn
from sklearn.linear_model import Ridge
from .bench import OUT, save, metrics


def run():
    torch.manual_seed(42)
    torch.set_num_threads(1)
    rows = json.loads((OUT / "japan.json").read_text())
    xs = sorted({r[0] for r in rows})
    assert len(xs) == 9
    dates = sorted({r[1] for r in rows})

    def split(points):
        a = []
        b = []
        for point in points:
            series = {d: [v, h] for x, d, v, h in rows if x == point}
            for j in range(4, len(dates)):
                window = dates[j - 4 : j + 1]
                if all(d in series for d in window):
                    a.append([series[d] for d in window[:-1]])
                    b.append(series[window[-1]][0])
        return np.array(a, dtype="f"), np.array(b, dtype="f")

    x, y = split(xs[:5])
    val, v = split(xs[5:7])
    test, t = split(xs[7:])

    def norm(a):
        return torch.tensor((a + 15) / 8).transpose(1, 2)

    net = nn.Sequential(nn.Conv1d(2, 8, 2), nn.ReLU(), nn.Flatten(), nn.Linear(24, 1))
    opt = torch.optim.Adam(net.parameters(), lr=0.015)
    best = float("inf")
    for epoch in range(60):
        opt.zero_grad()
        loss = nn.functional.mse_loss(
            net(norm(x)).flatten(), torch.tensor((y + 15) / 8)
        )
        loss.backward()
        opt.step()
        with torch.no_grad():
            err = float(
                (net(norm(val)).flatten() * 8 - 15 - torch.tensor(v)).abs().mean()
            )
            if err < best:
                best = err
                weights = {k: a.clone() for k, a in net.state_dict().items()}
    net.load_state_dict(weights)
    pred = net(norm(test)).detach().numpy().flatten() * 8 - 15
    ridge = Ridge(alpha=10).fit(x.reshape(len(x), -1), y)
    forecasts = {
        "Persistence": test[:, -1, 0],
        "Lag ridge": ridge.predict(test.reshape(len(t), -1)),
        "Temporal CNN": pred,
    }
    save(
        "temporal",
        dict(
            sha256=hashlib.sha256((OUT / "japan.json").read_bytes()).hexdigest(),
            train=len(y),
            validation=len(v),
            test=len(t),
            models={
                k: dict(
                    mae=float(np.abs(p - t).mean()),
                    **metrics((t < -16).astype(int), (p < -16).astype(float)),
                )
                for k, p in forecasts.items()
            },
        ),
    )


if __name__ == "__main__":
    run()
