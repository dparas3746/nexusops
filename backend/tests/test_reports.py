from fastapi.testclient import TestClient


def test_report_generation_and_pdf_csv_exports(
    client: TestClient, auth_headers: dict[str, str], enterprise_dataset_id: str
):
    gen = client.post(
        "/api/reports/generate",
        headers=auth_headers,
        json={"dataset_id": enterprise_dataset_id, "report_type": "executive_performance"},
    )
    assert gen.status_code == 201, gen.text
    rep_id = gen.json()["id"]

    pdf_resp = client.get(f"/api/reports/{rep_id}/export?format=pdf", headers=auth_headers)
    assert pdf_resp.status_code == 200
    assert pdf_resp.content.startswith(b"%PDF-")

    csv_resp = client.get(f"/api/reports/{rep_id}/export?format=csv", headers=auth_headers)
    assert csv_resp.status_code == 200
    assert len(csv_resp.content) > 20

