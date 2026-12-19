"""CPU reference U-Net. Validation selects the snapshot, test runs once."""

import torch, time, copy
from torch import nn
from .bench import dataset, score, save, metrics, verify


def block(a, b):
    return nn.Sequential(
        nn.Conv2d(a, b, 3, padding=1),
        nn.ReLU(),
        nn.Conv2d(b, b, 3, padding=1),
        nn.ReLU(),
    )


class UNet(nn.Module):
    def __init__(self):
        super().__init__()
        self.a = block(6, 8)
        self.b = block(8, 16)
        self.c = block(16, 32)
        self.down = nn.MaxPool2d(2)
        self.up = nn.Upsample(scale_factor=2)
        self.d = block(48, 16)
        self.e = block(24, 8)
        self.out = nn.Conv2d(8, 1, 1)

    def forward(self, x):
        a = self.a(x)
        b = self.b(self.down(a))
        c = self.c(self.down(b))
        d = self.d(torch.cat([b, self.up(c)], 1))
        return self.out(self.e(torch.cat([a, self.up(d)], 1)))[:, 0]


def data(s):
    x, y = dataset(s)
    return torch.from_numpy(x) / 15, torch.from_numpy(y)


if __name__ == "__main__":
    verify()
    torch.manual_seed(42)
    torch.set_num_threads(2)
    model = UNet()
    optim = torch.optim.Adam(model.parameters(), lr=0.004)
    x, y = data("train")
    v, w = data("validation")
    loss = nn.BCEWithLogitsLoss(pos_weight=torch.tensor(3.0))
    best = -1
    t = time.perf_counter()
    for epoch in range(14):
        for ids in torch.randperm(len(x)).split(4):
            z = model(x[ids])
            good = y[ids] >= 0
            if not good.any():
                continue
            optim.zero_grad()
            loss(z[good], y[ids][good].float()).backward()
            optim.step()
        with torch.no_grad():
            f = metrics(w.numpy(), model(v).sigmoid().numpy())["f1"]
            if f > best:
                best = f
                state = copy.deepcopy(model.state_dict())
                chosen = epoch + 1
            print(epoch, f, flush=True)
    fit = time.perf_counter() - t
    model.load_state_dict(state)
    torch.save(state, "results/unet.pt")
    x, y = data("test")
    t = time.perf_counter()
    with torch.no_grad():
        p = model(x).sigmoid().numpy()
    save(
        "unet",
        dict(
            **score("test", y.numpy(), p, time.perf_counter() - t),
            validation_f1=best,
            epoch=chosen,
            fit_seconds=fit,
        ),
    )
