"""Cross-platform project tasks. Run in an activated Python 3.12 environment."""

import argparse
import os
from pathlib import Path
from shutil import which
import subprocess
import sys

ROOT = Path(__file__).resolve().parent
FRONT = ROOT / "frontend"


def npm(*args):
    subprocess.run(
        [which("npm.cmd" if os.name == "nt" else "npm") or "npm", *args],
        cwd=FRONT,
        check=True,
        env=os.environ | {"PYTHON": sys.executable},
    )


def python(*args):
    subprocess.run([sys.executable, *args], cwd=ROOT, check=True)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("task", choices=("seed", "test", "dev", "build"))
    task = parser.parse_args().task
    if task == "seed":
        python("-m", "greencarbon.seed")
    elif task == "test":
        python("-m", "pytest", "-q")
        npm("run", "lint")
        npm("test")
        npm("run", "test:browser")
    elif task == "build":
        python("-m", "scripts.export_schema")
        npm("run", "generate")
        npm("run", "build")
    else:
        api = subprocess.Popen(
            [
                sys.executable,
                "-m",
                "uvicorn",
                "greencarbon.api.main:app",
                "--host",
                "127.0.0.1",
                "--port",
                "8000",
            ],
            cwd=ROOT,
        )
        try:
            npm("run", "dev", "--", "--host", "127.0.0.1")
        finally:
            api.terminate()
            api.wait(timeout=10)


if __name__ == "__main__":
    main()
