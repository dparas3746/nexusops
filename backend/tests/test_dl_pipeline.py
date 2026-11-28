from fastapi.testclient import TestClient


def test_pytorch_mlp_tabnet_autoencoder_and_compare(
    client: TestClient, auth_headers: dict[str, str], enterprise_dataset_id: str
):
    # 1. PyTorch MLP
    mlp = client.post(
        "/api/dl/train",
        headers=auth_headers,
        json={
            "dataset_id": enterprise_dataset_id,
            "architecture": "mlp",
            "task_type": "churn",
            "hyperparams": {"epochs": 8, "hidden_layers": [64, 32], "batch_size": 64},
        },
    )
    assert mlp.status_code == 201, mlp.text
    mlp_mv = mlp.json()["model_version_id"]

    mlp_pred = client.post("/api/dl/predict", headers=auth_headers, json={"model_version_id": mlp_mv, "limit": 4})
    assert mlp_pred.status_code == 200, mlp_pred.text
    assert len(mlp_pred.json()["predictions"]) == 4

    # 2. PyTorch TabNet
    tabnet = client.post(
        "/api/dl/train",
        headers=auth_headers,
        json={
            "dataset_id": enterprise_dataset_id,
            "architecture": "tabnet",
            "task_type": "churn",
            "hyperparams": {"epochs": 6, "n_steps": 3, "n_d": 16, "n_a": 16},
        },
    )
    assert tabnet.status_code == 201, tabnet.text

    # 3. PyTorch Denoising Autoencoder
    dae = client.post(
        "/api/dl/train",
        headers=auth_headers,
        json={
            "dataset_id": enterprise_dataset_id,
            "architecture": "denoising_autoencoder",
            "task_type": "anomaly",
            "hyperparams": {"epochs": 8, "latent_dim": 5},
        },
    )
    assert dae.status_code == 201, dae.text
    assert len(dae.json().get("anomaly_preview", [])) > 0

    # 4. Comparison endpoint
    cmp_resp = client.get(f"/api/dl/compare?dataset_id={enterprise_dataset_id}", headers=auth_headers)
    assert cmp_resp.status_code == 200
    assert len(cmp_resp.json()["items"]) >= 3

