import pytest
pytest.importorskip("fastapi")
from fastapi.testclient import TestClient
from agentspend_guard.api import app
c=TestClient(app)
def test_health_and_budget():
    assert c.get("/health").json()=={"status":"ok"}
    assert "remaining_cost" in c.get("/budget").json()
def test_reserve_commit_flow():
    r=c.post("/reserve",json={"label":"tool","cost":"0.10","tokens":10})
    assert r.status_code==201; rid=r.json()["id"]
    assert c.post(f"/commit/{rid}",json={"actual_cost":"0.05"}).status_code==200
def test_over_budget_returns_402():
    r=c.post("/reserve",json={"label":"huge","cost":"9999"})
    assert r.status_code==402
