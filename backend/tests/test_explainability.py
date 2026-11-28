from fastapi.testclient import TestClient


def test_shap_global_and_local_explanations(
    client: TestClient, auth_headers: dict[str, str], enterprise_dataset_id: str
):
    # Train a fast Random Forest churn model and inspect global + local SHAP
    rf = client.post(
        "/api/ml/train",
        headers=auth_headers,
        json={"dataset_id": enterprise_dataset_id, "task_type": "churn", "algorithm": "random_forest"},
    )
    assert rf.status_code == 201, rf.text
    mv_id = rf.json()["model_version_id"]

    shap_resp = client.post(
        "/api/explainability/shap",
        headers=auth_headers,
        json={"model_version_id": mv_id, "record_index": 0, "sample_size": 40},
    )
    assert shap_resp.status_code == 200, shap_resp.text
    body = shap_resp.json()
    assert len(body["global"]["global_importance"]) >= 3
    assert len(body["local"]["contributions"]) >= 3
    assert "causal" in body["global"]["disclaimer"].lower()

