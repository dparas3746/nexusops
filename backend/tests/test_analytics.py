from fastapi.testclient import TestClient


def test_executive_overview_and_honest_olist_guard(
    client: TestClient, auth_headers: dict[str, str], enterprise_dataset_id: str, olist_dataset_id: str
):
    ov = client.get(f"/api/analytics/overview?dataset_id={enterprise_dataset_id}", headers=auth_headers)
    assert ov.status_code == 200, ov.text
    data = ov.json()
    kpis = data["kpis"]
    assert kpis["total_revenue"] > 0
    assert kpis["profit_available"] is True
    assert kpis["inventory_risk"]["available"] is True
    assert len(data["charts"]["revenue_by_category"]) >= 3

    # Olist demo lacks unit_cost/profit & inventory stock; must report honestly rather than fabricating
    ov_olist = client.get(f"/api/analytics/overview?dataset_id={olist_dataset_id}", headers=auth_headers)
    assert ov_olist.status_code == 200
    okpis = ov_olist.json()["kpis"]
    assert okpis["total_revenue"] > 0
    assert okpis["profit_available"] is False
    assert okpis["total_profit"] is None
    assert okpis["inventory_risk"]["available"] is False


def test_eda_financial_customer_product(client: TestClient, auth_headers: dict[str, str], enterprise_dataset_id: str):
    eda = client.get(f"/api/analytics/eda?dataset_id={enterprise_dataset_id}", headers=auth_headers)
    assert eda.status_code == 200
    assert len(eda.json()["descriptive_stats"]) >= 5
    assert len(eda.json()["correlation_matrix"]["columns"]) >= 4

    fin = client.get(f"/api/analytics/financial?dataset_id={enterprise_dataset_id}", headers=auth_headers)
    assert fin.status_code == 200 and fin.json()["available"] is True

    cust = client.get(f"/api/analytics/customers?dataset_id={enterprise_dataset_id}", headers=auth_headers)
    assert cust.status_code == 200 and cust.json()["summary"]["total_customers"] > 100

    prod = client.get(f"/api/analytics/products?dataset_id={enterprise_dataset_id}", headers=auth_headers)
    assert prod.status_code == 200 and len(prod.json()["products"]) >= 10

