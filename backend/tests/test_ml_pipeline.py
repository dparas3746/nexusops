from fastapi.testclient import TestClient


def test_ml_segmentation_churn_clv_anomaly_profitability(
    client: TestClient, auth_headers: dict[str, str], enterprise_dataset_id: str, olist_dataset_id: str
):
    # 1. Customer Segmentation
    seg = client.post(
        "/api/ml/train",
        headers=auth_headers,
        json={"dataset_id": enterprise_dataset_id, "task_type": "segmentation", "algorithm": "kmeans", "hyperparams": {"n_clusters": 4}},
    )
    assert seg.status_code == 201, seg.text
    seg_data = seg.json()
    assert len(seg_data["cluster_profiles"]) == 4
    seg_view = client.get(f"/api/ml/segments/{seg_data['experiment_id']}", headers=auth_headers)
    assert seg_view.status_code == 200 and len(seg_view.json()["points"]) > 10

    # 2. Honest guard: Olist has no churn_label -> must return 400 rather than fabricating labels
    bad_churn = client.post(
        "/api/ml/train",
        headers=auth_headers,
        json={"dataset_id": olist_dataset_id, "task_type": "churn", "algorithm": "xgboost"},
    )
    assert bad_churn.status_code == 400

    # 3. Churn on Enterprise dataset + Predict from saved artifact
    churn = client.post(
        "/api/ml/train",
        headers=auth_headers,
        json={"dataset_id": enterprise_dataset_id, "task_type": "churn", "algorithm": "xgboost"},
    )
    assert churn.status_code == 201, churn.text
    mv_id = churn.json()["model_version_id"]

    pred = client.post(
        "/api/ml/predict",
        headers=auth_headers,
        json={"model_version_id": mv_id, "limit": 5},
    )
    assert pred.status_code == 200, pred.text
    assert len(pred.json()["predictions"]) == 5

    # 4. CLV Estimation (regression)
    clv = client.post(
        "/api/ml/train",
        headers=auth_headers,
        json={"dataset_id": enterprise_dataset_id, "task_type": "clv", "algorithm": "random_forest"},
    )
    assert clv.status_code == 201, clv.text
    metric_names = {m["metric_name"] for m in clv.json()["metrics"]}
    assert {"mae", "rmse", "r2"}.issubset(metric_names)

    # 5. Anomaly Detection (Isolation Forest)
    anom = client.post(
        "/api/ml/train",
        headers=auth_headers,
        json={"dataset_id": enterprise_dataset_id, "task_type": "anomaly", "algorithm": "isolation_forest"},
    )
    assert anom.status_code == 201, anom.text
    anoms = client.get(f"/api/ml/anomalies/{anom.json()['experiment_id']}?only_flagged=true", headers=auth_headers)
    assert anoms.status_code == 200 and len(anoms.json()["items"]) > 0
    assert "fraud" not in anoms.json()["items"][0]["explanation_text"].lower() or "not automatically classified as fraud" in anoms.json()["items"][0]["explanation_text"].lower()

    # 6. Product Profitability Classification (CatBoost)
    prof = client.post(
        "/api/ml/train",
        headers=auth_headers,
        json={"dataset_id": enterprise_dataset_id, "task_type": "profitability", "algorithm": "catboost"},
    )
    assert prof.status_code == 201, prof.text

