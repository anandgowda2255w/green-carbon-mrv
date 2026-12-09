import json
from greencarbon.api.main import app
from greencarbon.models import ROOT

if __name__ == "__main__":
    (ROOT / "frontend/openapi.json").write_text(
        json.dumps(app.openapi(), ensure_ascii=False, indent=2), encoding="utf-8"
    )
