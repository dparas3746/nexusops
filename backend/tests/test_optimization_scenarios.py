from fastapi.testclient import TestClient


def test_ortools_optimization_solvers_and_scenario_simulator(
    client: TestClient, auth_headers: dict[str, str], enterprise_dataset_id: str
):
    # 1. Budget Allocation (₹10,00,000)
    b_resp = client.post(
        "/api/optimization/budget",
        headers=auth_headers,
        json={"dataset_id": enterprise_dataset_id, "total_budget": 1000000, "min_share_pct": 8, "max_share_pct": 40},
    )
    assert b_resp.status_code == 200, b_resp.text
    b_data = b_resp.json()
    assert b_data["solver_status"] == "OPTIMAL"
    assert b_data["constraint_satisfaction"]["budget_cap_satisfied"] is True
    assert b_data["constraint_satisfaction"]["bounds_satisfied"] is True
    assert b_data["total_allocated"] <= 1000000.05

    # 2. Inventory Reorder Optimization
    inv_resp = client.post(
        "/api/optimization/inventory",
        headers=auth_headers,
        json={"dataset_id": enterprise_dataset_id, "reorder_budget": 250000, "max_warehouse_units": 1500},
    )
    assert inv_resp.status_code == 200, inv_resp.text
    assert inv_resp.json()["constraint_satisfaction"]["budget_cap_satisfied"] is True
    assert inv_resp.json()["constraint_satisfaction"]["warehouse_capacity_satisfied"] is True

    # 3. Profitability, Retention, Resource optimizations
    for ep in ("profitability", "retention", "resources"):
        r = client.post(
            f"/api/optimization/{ep}",
            headers=auth_headers,
            json={"dataset_id": enterprise_dataset_id, "total_budget": 500000, "min_share_pct": 5, "max_share_pct": 50},
        )
        assert r.status_code == 200, f"{ep}: {r.text}"

    # 4. What-If Scenario Simulator
    sim = client.post(
        "/api/scenarios/simulate",
        headers=auth_headers,
        json={
            "dataset_id": enterprise_dataset_id,
            "name": "Margin Expansion Test",
            "price_change_pct": 6.0,
            "discount_delta_pct": -3.0,
            "operating_cost_change_pct": -4.0,
        },
    )
    assert sim.status_code == 200, sim.text
    s_data = sim.json()
    assert s_data["simulated_kpis"]["total_profit"] != s_data["baseline_kpis"]["total_profit"]

