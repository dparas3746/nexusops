from fastapi.testclient import TestClient


def test_health_and_auth_flow(client: TestClient, auth_headers: dict[str, str]):
    h = client.get("/health")
    assert h.status_code == 200
    assert h.json()["status"] == "ok"

    prof = client.get("/api/auth/profile", headers=auth_headers)
    assert prof.status_code == 200
    assert prof.json()["role"] == "administrator"

    # Unauthenticated request must fail
    unauth = client.get("/api/datasets")
    assert unauth.status_code == 401


def test_rbac_and_cross_org_isolation(client: TestClient, auth_headers: dict[str, str], enterprise_dataset_id: str):
    # Register a second organization
    r2 = client.post(
        "/api/auth/register",
        json={
            "email": "other@orgtwo.io",
            "password": "OtherPassword123!",
            "full_name": "Org Two Admin",
            "organization_name": "Org Two Inc",
        },
    )
    assert r2.status_code == 201
    org2_headers = {"Authorization": f"Bearer {r2.json()['access_token']}"}

    # Org 2 must NOT access Org 1's dataset
    leak_attempt = client.get(f"/api/datasets/{enterprise_dataset_id}", headers=org2_headers)
    assert leak_attempt.status_code == 404

    # Invite an executive_viewer in Org 1 and verify RBAC blocks ml:train
    ws_resp = client.get("/api/workspaces", headers=auth_headers)
    ws_id = ws_resp.json()["items"][0]["id"]

    inv = client.post(
        f"/api/workspaces/{ws_id}/members",
        headers=auth_headers,
        json={
            "email": "viewer@nexusops-test.io",
            "full_name": "Exec Viewer",
            "password": "ViewerPassword123!",
            "role": "executive_viewer",
        },
    )
    assert inv.status_code == 201

    login_v = client.post(
        "/api/auth/login",
        json={"email": "viewer@nexusops-test.io", "password": "ViewerPassword123!"},
    )
    v_headers = {"Authorization": f"Bearer {login_v.json()['access_token']}"}

    blocked = client.post(
        "/api/ml/train",
        headers=v_headers,
        json={"dataset_id": enterprise_dataset_id, "task_type": "churn", "algorithm": "logistic_regression"},
    )
    assert blocked.status_code == 403

