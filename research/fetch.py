"""Download a fixed Sen1Floods11 v1.1 sample and verify its identity."""

import hashlib, json, subprocess
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor

ROOT = Path(__file__).resolve().parent
DATA = ROOT.parent / "data/cache/flood"
SPLIT = json.loads((ROOT / "split.json").read_text())
BASE = "https://storage.googleapis.com/sen1floods11/v1.1/data/flood_events/HandLabeled"


def fetch(name):
    p = DATA / name
    if not p.exists():
        tmp = p.with_suffix(".part")
        band = p.stem.split("_")[-1]
        subprocess.run(
            [
                "curl",
                "-fsSL",
                "--max-time",
                "90",
                "--retry",
                "3",
                f"{BASE}/{band}/{name}?alt=media",
                "-o",
                str(tmp),
            ],
            check=True,
        )
        if tmp.stat().st_size < 128:
            raise ValueError(name)
        tmp.replace(p)
    return name, hashlib.sha256(p.read_bytes()).hexdigest()


def main():
    DATA.mkdir(parents=True, exist_ok=True)
    names = [
        f"{i}_{b}.tif"
        for rows in SPLIT.values()
        for i in rows
        for b in ["S1Hand", "LabelHand"]
    ]
    with ThreadPoolExecutor(8) as pool:
        hashes = dict(pool.map(fetch, names))
    lock = ROOT / "sha256.json"
    hashes["split"] = hashlib.sha256((ROOT / "split.json").read_bytes()).hexdigest()
    if lock.exists():
        if hashes != json.loads(lock.read_text()):
            raise ValueError("Benchmark checksum mismatch")
    else:
        lock.write_text(json.dumps(hashes, indent=2))


if __name__ == "__main__":
    main()
