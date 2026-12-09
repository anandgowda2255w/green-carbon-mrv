import pytest
from greencarbon.methodology import METHODS, estimate


def test_method_selection(config):
    report = estimate({"methodology": "simplified_ipcc"}, [], config)
    assert report["varying_factors"] == ["ef_c"] and report["version"]
    with pytest.raises(ValueError, match="methodology"):
        METHODS["jcredit_nakaboshi"].estimate([], config)


def test_project_cannot_switch_to_jcredit(database):
    from fastapi.testclient import TestClient
    from greencarbon.api.main import app
    from greencarbon.seed import seed

    seed()
    api = TestClient(app)
    resp = api.post(
        "/mrv/projects/niigata-demo/methodology",
        json={"methodology": "jcredit_nakaboshi"},
    )
    assert resp.status_code == 409
    assert "J-Credit methodology is not implemented yet" in resp.json()["detail"]
    ws = api.get("/mrv/workspace").json()
    assert ws["methodology"] == "simplified_ipcc" and not ws["methodology_pending"]


def test_workspace_never_fails_on_pending_methodology(database):
    from fastapi.testclient import TestClient
    from greencarbon import store as s
    from greencarbon.api.main import app
    from greencarbon.seed import seed

    seed()
    with s.transaction() as conn:  # e.g. set directly in the database
        conn.execute(s.projects.update().values(methodology="jcredit_nakaboshi"))
    api = TestClient(app)
    resp = api.get("/mrv/workspace")
    assert resp.status_code == 200
    ws = resp.json()
    assert ws["methodology_pending"] and ws["total"]["reduction_tco2e"] == 0
    assert all(f["estimate"] is None for f in ws["fields"])
    draft = api.get("/mrv/draft/xlsx?project=niigata-demo&year=2026")
    assert draft.status_code == 200


@pytest.mark.skip(
    reason="Official PDF and page-cited worked examples have not been supplied or reviewed."
)
def test_official_worked_example():
    pass
