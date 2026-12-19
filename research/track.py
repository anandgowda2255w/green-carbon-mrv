"""Local MLflow replay of the frozen experiment results."""

import json, hashlib
from pathlib import Path
import mlflow


def load(name):
    return json.loads(Path("results", name + ".json").read_text())


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


if __name__ == "__main__":
    mlflow.set_tracking_uri("sqlite:///experiments.db")
    mlflow.set_experiment("Niigata radar and regional water masks")
    for name, row in {
        **load("test"),
        "U-Net": load("unet"),
        **load("temporal")["models"],
    }.items():
        with mlflow.start_run(run_name=name):
            mlflow.log_params(
                {
                    "seed": 42,
                    "task": "VV forecast" if "mae" in row else "water",
                    "data_digest": digest(
                        "results/japan.json" if "mae" in row else "research/sha256.json"
                    ),
                }
            )
            mlflow.log_metrics(
                {
                    key: row[key]
                    for key in (
                        ["mae"]
                        if "mae" in row
                        else ["precision", "recall", "f1", "iou", "seconds"]
                    )
                }
            )
            if name == "LightGBM":
                mlflow.log_artifact("results/water.txt")
