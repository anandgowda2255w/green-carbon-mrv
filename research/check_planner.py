"""Run the fixed bilingual planner cases only against a local endpoint."""

from greencarbon.planner import CASES, plan
import os, time, json
from pathlib import Path
from urllib.parse import urlsplit

if __name__ == "__main__":
    if urlsplit(os.environ["LLM_BASE_URL"]).hostname not in [
        "localhost",
        "127.0.0.1",
    ] or os.getenv("LLM_API_KEY"):
        raise ValueError("Use an unkeyed loopback server")
    results = []
    for status in CASES:
        t = time.monotonic()
        action, source = plan(status, True)
        results.append(
            dict(
                status=status,
                action=action,
                source=source,
                seconds=time.monotonic() - t,
            )
        )
    Path("results/planner.json").write_text(
        json.dumps(dict(model=os.environ["LLM_MODEL"], cases=results), indent=2)
    )
