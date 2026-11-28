import uuid
from typing import Literal, Optional
from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from fastapi.responses import Response
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.api.deps import get_client_ip, require_permission
from app.api.routes.datasets import get_org_dataset, load_dataset_dataframe
from app.core.audit import log_audit
from app.core.database import get_db
from app.core.storage import storage_backend
from app.models.entities import BusinessReport, User
from app.services.reporting.report_builder import (
    build_report_payload,
    render_csv_bytes,
    render_pdf_bytes,
)

router = APIRouter(prefix="/reports", tags=["Executive Reporting"])


class GenerateReportRequest(BaseModel):
    dataset_id: str
    report_type: Literal[
        "executive_performance",
        "financial_intelligence",
        "customer_analytics",
        "product_profitability",
        "ml_evaluation",
        "dl_evaluation",
        "business_anomaly",
        "decision_optimization",
    ]
    title: Optional[str] = None


@router.post("/generate", status_code=status.HTTP_201_CREATED)
def generate_report(
    payload: GenerateReportRequest,
    request: Request,
    user: User = Depends(require_permission("reports:generate")),
    db: Session = Depends(get_db),
):
    ds = get_org_dataset(db, payload.dataset_id, user.organization_id)
    df = load_dataset_dataframe(ds, prefer_cleaned=True)

    rep_data = build_report_payload(payload.report_type, ds, df, db, user.organization_id)
    if payload.title:
        rep_data["title"] = payload.title

    pdf_bytes = render_pdf_bytes(rep_data)
    csv_bytes = render_csv_bytes(rep_data)

    rep_id = str(uuid.uuid4())
    pdf_path = f"reports/{user.organization_id}/{rep_id}.pdf"
    csv_path = f"reports/{user.organization_id}/{rep_id}.csv"
    storage_backend.save_bytes(pdf_path, pdf_bytes, content_type="application/pdf")
    storage_backend.save_bytes(csv_path, csv_bytes, content_type="text/csv")

    report = BusinessReport(
        id=rep_id,
        organization_id=user.organization_id,
        workspace_id=ds.workspace_id,
        dataset_id=ds.id,
        report_type=payload.report_type,
        title=rep_data["title"],
        pdf_storage_path=pdf_path,
        csv_storage_path=csv_path,
        metadata_json={
            "dataset_name": ds.name,
            "generated_at": rep_data["generated_at"],
            "recommendations": rep_data["recommendations"],
            "sections_count": len(rep_data["sections"]),
        },
        created_by=user.id,
    )
    db.add(report)
    db.commit()
    db.refresh(report)

    log_audit(
        db,
        organization_id=user.organization_id,
        user_id=user.id,
        action="report.generated",
        resource_type="business_report",
        resource_id=report.id,
        details={"report_type": report.report_type, "dataset_id": ds.id},
        ip_address=get_client_ip(request),
    )

    return {
        "id": report.id,
        "report_type": report.report_type,
        "title": report.title,
        "dataset_id": report.dataset_id,
        "metadata": report.metadata_json,
        "preview": rep_data,
        "created_at": report.created_at,
    }


@router.get("")
def list_reports(
    limit: int = Query(default=50, ge=1, le=100),
    user: User = Depends(require_permission("analytics:read")),
    db: Session = Depends(get_db),
):
    items = (
        db.query(BusinessReport)
        .filter(BusinessReport.organization_id == user.organization_id)
        .order_by(BusinessReport.created_at.desc())
        .limit(limit)
        .all()
    )
    return {
        "items": [
            {
                "id": r.id,
                "report_type": r.report_type,
                "title": r.title,
                "dataset_id": r.dataset_id,
                "metadata": r.metadata_json,
                "created_at": r.created_at,
            }
            for r in items
        ]
    }


@router.get("/{report_id}/export")
def export_report(
    report_id: str,
    format: Literal["pdf", "csv"] = Query(default="pdf"),
    user: User = Depends(require_permission("reports:generate")),
    db: Session = Depends(get_db),
):
    report = (
        db.query(BusinessReport)
        .filter(BusinessReport.id == report_id, BusinessReport.organization_id == user.organization_id)
        .first()
    )
    if not report:
        raise HTTPException(status_code=404, detail="Report not found")

    if format == "pdf":
        if not report.pdf_storage_path:
            raise HTTPException(status_code=404, detail="PDF file unavailable")
        data = storage_backend.read_bytes(report.pdf_storage_path)
        return Response(
            content=data,
            media_type="application/pdf",
            headers={"Content-Disposition": f'attachment; filename="nexusops_{report.report_type}.pdf"'},
        )

    if not report.csv_storage_path:
        raise HTTPException(status_code=404, detail="CSV file unavailable")
    data = storage_backend.read_bytes(report.csv_storage_path)
    return Response(
        content=data,
        media_type="text/csv",
        headers={"Content-Disposition": f'attachment; filename="nexusops_{report.report_type}.csv"'},
    )

