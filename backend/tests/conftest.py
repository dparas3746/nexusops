import os
from pathlib import Path
import tempfile
import pytest
from fastapi.testclient import TestClient

# Configure isolated test DB & storage before importing app
TEST_TMP = Path(tempfile.mkdtemp(prefix="nexusops_test_"))
os.environ["DATABASE_URL"] = f"sqlite:///{TEST_TMP / 'test.db'}"
os.environ["STORAGE_ROOT"] = str(TEST_TMP / "storage")
os.environ["MLFLOW_TRACKING_URI"] = f"file:///{(TEST_TMP / 'mlruns').as_posix()}"
os.environ["AUTH_MODE"] = "local"
os.environ["STORAGE_MODE"] = "local"

from app.core.database import init_db  # noqa: E402
from app.main import app  # noqa: E402


@pytest.fixture(scope="session", autouse=True)
def setup_database():
    init_db()
    yield


@pytest.fixture(scope="session")
def client() -> TestClient:
    return TestClient(app)


@pytest.fixture(scope="session")
def auth_headers(client: TestClient) -> dict[str, str]:
    resp = client.post(
        "/api/auth/register",
        json={
            "email": "admin@nexusops-test.io",
            "password": "StrongPassword123!",
            "full_name": "Test Admin",
            "organization_name": "NexusOps QA Org",
            "industry": "Enterprise SaaS",
            "currency": "INR",
        },
    )
    assert resp.status_code == 201, resp.text
    token = resp.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture(scope="session")
def enterprise_dataset_id(client: TestClient, auth_headers: dict[str, str]) -> str:
    resp = client.post(
        "/api/datasets/load-demo",
        headers=auth_headers,
        json={"demo_type": "enterprise_retail"},
    )
    assert resp.status_code == 201, resp.text
    ds_id = resp.json()["id"]
    clean_resp = client.post(f"/api/datasets/{ds_id}/clean", headers=auth_headers, json={})
    assert clean_resp.status_code == 200, clean_resp.text
    return ds_id


@pytest.fixture(scope="session")
def olist_dataset_id(client: TestClient, auth_headers: dict[str, str]) -> str:
    resp = client.post(
        "/api/datasets/load-demo",
        headers=auth_headers,
        json={"demo_type": "olist_ecommerce"},
    )
    assert resp.status_code == 201, resp.text
    return resp.json()["id"]

