import io
from typing import Optional
import pandas as pd
from fastapi import APIRouter, Depends, Query
from fastapi.responses import Response
from sqlalchemy.orm import Session

from app.api.deps import require_permission
from app.api.routes.datasets import get_org_dataset, load_dataset_dataframe
from app.core.database import get_db
from app.models.entities import User
from app.services.analytics.domain_bi import (
    compute_customer_intelligence,
    compute_financial_intelligence,
    compute_product_intelligence,
)
from app.services.analytics.eda import compute_eda_report
from app.services.analytics.overview import compute_executive_overview

router = APIRouter(prefix="/analytics", tags=["Analytics & BI"])


@router.get("/overview")
def analytics_overview(
    dataset_id: str = Query(...),
    start_date: Optional[str] = Query(default=None),
    end_date: Optional[str] = Query(default=None),
    region: Optional[str] = Query(default=None),
    category: Optional[str] = Query(default=None),
    product: Optional[str] = Query(default=None),
    customer: Optional[str] = Query(default=None),
    user: User = Depends(require_permission("analytics:read")),
    db: Session = Depends(get_db),
):
    ds = get_org_dataset(db, dataset_id, user.organization_id)
    df = load_dataset_dataframe(ds, prefer_cleaned=True)
    result = compute_executive_overview(
        df,
        start_date=start_date,
        end_date=end_date,
        region=region,
        category=category,
        product=product,
        customer=customer,
    )
    return {
        "dataset": {"id": ds.id, "name": ds.name, "source_type": ds.source_type, "version": ds.version},
        **result,
    }


@router.get("/eda")
def analytics_eda(
    dataset_id: str = Query(...),
    start_date: Optional[str] = Query(default=None),
    end_date: Optional[str] = Query(default=None),
    region: Optional[str] = Query(default=None),
    category: Optional[str] = Query(default=None),
    user: User = Depends(require_permission("analytics:read")),
    db: Session = Depends(get_db),
):
    ds = get_org_dataset(db, dataset_id, user.organization_id)
    df = load_dataset_dataframe(ds, prefer_cleaned=True)
    result = compute_eda_report(df, start_date=start_date, end_date=end_date, region=region, category=category)
    return {"dataset": {"id": ds.id, "name": ds.name, "source_type": ds.source_type}, **result}


@router.get("/financial")
def analytics_financial(
    dataset_id: str = Query(...),
    start_date: Optional[str] = Query(default=None),
    end_date: Optional[str] = Query(default=None),
    region: Optional[str] = Query(default=None),
    category: Optional[str] = Query(default=None),
    user: User = Depends(require_permission("analytics:read")),
    db: Session = Depends(get_db),
):
    ds = get_org_dataset(db, dataset_id, user.organization_id)
    df = load_dataset_dataframe(ds, prefer_cleaned=True)
    return compute_financial_intelligence(
        df, start_date=start_date, end_date=end_date, region=region, category=category
    )


@router.get("/customers")
def analytics_customers(
    dataset_id: str = Query(...),
    region: Optional[str] = Query(default=None),
    category: Optional[str] = Query(default=None),
    user: User = Depends(require_permission("analytics:read")),
    db: Session = Depends(get_db),
):
    ds = get_org_dataset(db, dataset_id, user.organization_id)
    df = load_dataset_dataframe(ds, prefer_cleaned=True)
    return compute_customer_intelligence(df, region=region, category=category)


@router.get("/products")
def analytics_products(
    dataset_id: str = Query(...),
    region: Optional[str] = Query(default=None),
    category: Optional[str] = Query(default=None),
    user: User = Depends(require_permission("analytics:read")),
    db: Session = Depends(get_db),
):
    ds = get_org_dataset(db, dataset_id, user.organization_id)
    df = load_dataset_dataframe(ds, prefer_cleaned=True)
    return compute_product_intelligence(df, region=region, category=category)


@router.get("/export")
def export_analytics_csv(
    dataset_id: str = Query(...),
    user: User = Depends(require_permission("analytics:read")),
    db: Session = Depends(get_db),
):
    ds = get_org_dataset(db, dataset_id, user.organization_id)
    df = load_dataset_dataframe(ds, prefer_cleaned=True)
    overview = compute_executive_overview(df)
    rows = overview.get("charts", {}).get("revenue_by_category", [])
    out_df = pd.DataFrame(rows) if rows else pd.DataFrame([overview.get("kpis", {})])
    csv_bytes = out_df.to_csv(index=False).encode("utf-8")
    return Response(
        content=csv_bytes,
        media_type="text/csv",
        headers={"Content-Disposition": f'attachment; filename="nexusops_analytics_{ds.id[:8]}.csv"'},
    )
