"""Isolated seeded backend for Playwright. The mocked model still calls a real data tool."""

import os
from tempfile import TemporaryDirectory
from pathlib import Path
from types import SimpleNamespace as Obj
from unittest.mock import patch
import uvicorn
from greencarbon.seed import seed
from greencarbon.api.main import app


class OfflineChat:
    def chat(self, **kwargs):
        if kwargs["messages"][-1].get("role") == "tool":
            return Obj(message=Obj(content="Total 999999", tool_calls=[]))
        call = Obj(function=Obj(name="get_total_reduction", arguments={"year": 2026}))
        return Obj(message=Obj(content="", tool_calls=[call]))


if __name__ == "__main__":
    with TemporaryDirectory() as tmp, patch(
        "greencarbon.local_ai.client", return_value=OfflineChat()
    ):
        if os.getenv("MRV_TEST_DATABASE_URL"):
            os.environ.pop("MRV_TEST_SQLITE", None)
            os.environ["DATABASE_URL"] = os.environ["MRV_TEST_DATABASE_URL"]
        else:
            os.environ["MRV_TEST_SQLITE"] = str(Path(tmp) / "browser.db")
        os.environ["ADVISOR_SCHEDULE"] = "0"
        os.environ["DEMO_AUTH"] = "1"  # the browser tests use the demo role switcher
        seed()
        uvicorn.run(app, host="127.0.0.1", port=8068)
