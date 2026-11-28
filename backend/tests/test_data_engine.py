import io
import pandas as pd
from fastapi.testclient import TestClient


def test_csv_upload_quality_and_non_destructive_cleaning(client: TestClient, auth_headers: dict[str, str]):
    df = pd.DataFrame(
        {
            "order_id": ["O1", "O2", "O2", "O3", "O4", "O5", "O6", "O7", "O8", "O9"],
            "customer_id": ["C1", "C2", "C2", "C3", "C4", "C5", "C6", "C7", "C8", "C9"],
            "category": [" cloud ", "Cloud", "Cloud", "Security", "Security", "Analytics", "Analytics", "Cloud", "Security", "Cloud"],
            "revenue": [1000.0, 2500.0, 2500.0, 1800.0, None, 2200.0, 1950.0, 3100.0, 2700.0, 2100.0],
            "discount_pct": [10.0, 15.0, 15.0, 120.0, 5.0, 8.0, 12.0, 6.0, 9.0, 11.0],
        }
    )
    csv_bytes = df.to_csv(index=False).encode("utf-8")

    up = client.post(
        "/api/datasets/upload",
        headers=auth_headers,
        files={"file": ("dirty_sales.csv", io.BytesIO(csv_bytes), "text/csv")},
    )
    assert up.status_code == 201, up.text
    ds = up.json()
    assert ds["row_count"] == 10

    q_before = client.get(f"/api/datasets/{ds['id']}/quality", headers=auth_headers).json()
    assert q_before["before_cleaning"]["duplicate_rows"] == 1
    assert q_before["before_cleaning"]["missing_cells"] == 1
    assert q_before["before_cleaning"]["invalid_records"] == 1

    clean_resp = client.post(f"/api/datasets/{ds['id']}/clean", headers=auth_headers, json={})
    assert clean_resp.status_code == 200, clean_resp.text
    cleaned = clean_resp.json()
    assert cleaned["after_cleaning"]["duplicate_rows"] == 0
    assert cleaned["after_cleaning"]["missing_cells"] == 0
    assert cleaned["after_cleaning"]["invalid_records"] == 0
    assert cleaned["after_cleaning"]["quality_score"] >= cleaned["before_cleaning"]["quality_score"]

    # Raw original dataset must remain untouched
    raw_prev = client.get(f"/api/datasets/{ds['id']}/preview?stage=raw", headers=auth_headers).json()
    assert raw_prev["total_rows"] == 10
    cleaned_prev = client.get(f"/api/datasets/{ds['id']}/preview?stage=cleaned", headers=auth_headers).json()
    assert cleaned_prev["total_rows"] == 9

