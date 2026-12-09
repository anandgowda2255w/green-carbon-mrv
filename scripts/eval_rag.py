"""Run as python -m scripts.eval_rag labels.csv . Columns: question,file,page."""

import argparse
import csv
from greencarbon.assistant.rag import retrieve


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("labels")
    parser.add_argument("--thresholds", nargs="+", type=float, default=[0.4, 0.55, 0.7])
    args = parser.parse_args()
    with open(args.labels, encoding="utf-8-sig") as handle:
        labels = list(csv.DictReader(handle))
    for threshold in args.thresholds:
        hits = 0
        for row in labels:
            chunks = retrieve(row["question"], threshold=threshold)["chunks"]
            hits += any(
                c["file"] == row["file"] and c["page"] == int(row["page"])
                for c in chunks
            )
        print(f"{threshold:.2f}  {hits}/{len(labels)}  {hits/max(1,len(labels)):.1%}")


if __name__ == "__main__":
    main()
