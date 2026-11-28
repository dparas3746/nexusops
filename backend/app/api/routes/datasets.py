import io
from pathlib import Path
from typing import Optional
import uuid
import pandas as pd
from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, Request, UploadFile, status
from fastapi.responses import Response
from sqlalchemy.orm import Session

from app.api.deps import get_client_ip, get_current_user, get_org_workspace, require_permission
from app.core.audit import log_audit
from app.core.config import get_settings
from app.core.database import get_db
from app.core.storage import storage_backend
from app.data.demo_datasets import ensure_demo_datasets
from app.data.olist_etl import run_olist_etl
from app.models.entities import DataQualityReport, Dataset, DatasetColumn, User
from app.schemas.datasets import CleanDatasetRequest, LoadDemoRequest
from app.services.data_engine.cleaner import clean_dataframe
from app.services.data_engine.profiler import profile_dataframe

router = APIRouter(prefix="/datasets", tags=["Data Intelligence Engine"])
settings = get_settings()

ALLOWED_EXTENSIONS = {".csv", ".xlsx", ".xls"}


def _read_uploaded_df(filename: str, content: bytes) -> pd.DataFrame:
    ext = Path(filename).suffix.lower()
    if ext not in ALLOWED_EXTENSIONS:
        raise HTTPException(
            status_code=400,
            detail=f"Unsupported file format '{ext}'. Allowed formats: CSV, XLSX, XLS.",
        )
    buf = io.BytesIO(content)
    try:
        if ext == ".csv":
            df = pd.read_csv(buf)
        else:
            df = pd.read_excel(buf)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Failed to parse dataset file: {exc}")
    if df.empty or len(df.columns) < 2:
        raise HTTPException(status_code=400, detail="Dataset must contain at least 1 row and 2 columns.")
    return df


def _persist_new_dataset(
    db: Session,
    user: User,
    workspace_id: str,
    name: str,
    source_type: str,
    dataset_domain: str,
    raw_bytes: bytes,
    df: pd.DataFrame,
) -> Dataset:
    dataset_id = str(uuid.uuid4())
    raw_rel_path = f"datasets/{user.organization_id}/{dataset_id}/v1_raw.csv"
    csv_bytes = df.to_csv(index=False).encode("utf-8") if not name.lower().endswith(".csv") else raw_bytes
    storage_backend.save_bytes(raw_rel_path, csv_bytes, content_type="text/csv")

    profile = profile_dataframe(df)

    ds = Dataset(
        id=dataset_id,
        organization_id=user.organization_id,
        workspace_id=workspace_id,
        name=name,
        source_type=source_type,
        dataset_domain=dataset_domain,
        version=1,
        raw_storage_path=raw_rel_path,
        row_count=profile["total_records"],
        column_count=profile["total_columns"],
        file_size_bytes=len(csv_bytes),
        quality_score=profile["quality_score"],
        status="profiled",
        capabilities_json=profile["capabilities"],
        created_by=user.id,
    )
    db.add(ds)
    db.flush()

    for col_info in profile["columns"]:
        db.add(
            DatasetColumn(
                dataset_id=ds.id,
                column_name=col_info["column_name"],
                inferred_dtype=col_info["inferred_dtype"],
                semantic_role=col_info["semantic_role"],
                null_count=col_info["null_count"],
                null_pct=col_info["null_pct"],
                unique_count=col_info["unique_count"],
                stats_json=col_info["stats"],
            )
        )

    db.add(
        DataQualityReport(
            dataset_id=ds.id,
            organization_id=user.organization_id,
            stage="before_cleaning",
            total_records=profile["total_records"],
            total_columns=profile["total_columns"],
            missing_cells=profile["missing_cells"],
            duplicate_rows=profile["duplicate_rows"],
            outlier_count=profile["outlier_count"],
            invalid_records=profile["invalid_records"],
            quality_score=profile["quality_score"],
            operations_json=[],
            summary_json={"consistency_checks": profile["consistency_checks"]},
        )
    )
    db.commit()
    db.refresh(ds)
    return ds


def load_dataset_dataframe(ds: Dataset, prefer_cleaned: bool = True) -> pd.DataFrame:
    path = ds.cleaned_storage_path if (prefer_cleaned and ds.cleaned_storage_path) else ds.raw_storage_path
    raw = storage_backend.read_bytes(path)
    return pd.read_csv(io.BytesIO(raw))


def get_org_dataset(db: Session, dataset_id: str, organization_id: str) -> Dataset:
    ds = (
        db.query(Dataset)
        .filter(Dataset.id == dataset_id, Dataset.organization_id == organization_id)
        .first()
    )
    if not ds:
        raise HTTPException(status_code=404, detail="Dataset not found in your organization")
    return ds


@router.post("/upload", status_code=status.HTTP_201_CREATED)
async def upload_dataset(
    request: Request,
    file: UploadFile = File(...),
    name: Optional[str] = Form(default=None),
    workspace_id: Optional[str] = Form(default=None),
    user: User = Depends(require_permission("datasets:write")),
    db: Session = Depends(get_db),
):
    content = await file.read()
    max_bytes = settings.MAX_UPLOAD_MB * 1024 * 1024
    if len(content) > max_bytes:
        raise HTTPException(status_code=413, detail=f"File exceeds {settings.MAX_UPLOAD_MB} MB upload limit")

    ws = get_org_workspace(workspace_id, user, db)
    filename = file.filename or "dataset.csv"
    df = _read_uploaded_df(filename, content)

    ds = _persist_new_dataset(
        db=db,
        user=user,
        workspace_id=ws.id,
        name=(name or Path(filename).stem).strip(),
        source_type="upload",
        dataset_domain="custom",
        raw_bytes=content,
        df=df,
    )
    log_audit(
        db,
        organization_id=user.organization_id,
        user_id=user.id,
        action="dataset.uploaded",
        resource_type="dataset",
        resource_id=ds.id,
        details={"name": ds.name, "rows": ds.row_count, "columns": ds.column_count},
        ip_address=get_client_ip(request),
    )
    return _serialize_dataset(ds)


@router.post("/load-demo", status_code=status.HTTP_201_CREATED)
def load_demo_dataset(
    payload: LoadDemoRequest,
    request: Request,
    user: User = Depends(require_permission("datasets:write")),
    db: Session = Depends(get_db),
):
    ws = get_org_workspace(payload.workspace_id, user, db)
    demo_dir = Path(__file__).resolve().parents[4] / "data" / "demo"
    paths = ensure_demo_datasets(demo_dir)
    target = paths[payload.demo_type]
    raw_bytes = target.read_bytes()
    df = pd.read_csv(io.BytesIO(raw_bytes))

    if payload.demo_type == "enterprise_retail":
        display_name = "Demo: Enterprise Retail & SaaS Operations (Labeled)"
        domain = "enterprise_churn_inventory"
    else:
        display_name = "Demo: Olist E-Commerce Orders Schema"
        domain = "ecommerce_orders"

    ds = _persist_new_dataset(
        db=db,
        user=user,
        workspace_id=ws.id,
        name=display_name,
        source_type="demo_synthetic",
        dataset_domain=domain,
        raw_bytes=raw_bytes,
        df=df,
    )
    log_audit(
        db,
        organization_id=user.organization_id,
        user_id=user.id,
        action="dataset.demo_loaded",
        resource_type="dataset",
        resource_id=ds.id,
        details={"demo_type": payload.demo_type, "rows": ds.row_count},
        ip_address=get_client_ip(request),
    )
    return _serialize_dataset(ds)


@router.post("/run-olist-etl", status_code=status.HTTP_201_CREATED)
def trigger_olist_etl(
    request: Request,
    workspace_id: Optional[str] = Query(default=None),
    user: User = Depends(require_permission("datasets:write")),
    db: Session = Depends(get_db),
):
    ws = get_org_workspace(workspace_id, user, db)
    root = Path(__file__).resolve().parents[4]
    raw_dir = root / "data" / "raw" / "olist"
    out_dir = root / "data" / "demo" / "olist_processed"
    try:
        etl_info = run_olist_etl(raw_dir, out_dir)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    orders_bytes = Path(etl_info["orders_path"]).read_bytes()
    orders_df = pd.read_csv(io.BytesIO(orders_bytes))
    ds = _persist_new_dataset(
        db=db,
        user=user,
        workspace_id=ws.id,
        name="Olist Brazilian E-Commerce (ETL Analytical Orders)",
        source_type="olist_etl",
        dataset_domain="ecommerce_orders",
        raw_bytes=orders_bytes,
        df=orders_df,
    )
    log_audit(
        db,
        organization_id=user.organization_id,
        user_id=user.id,
        action="dataset.olist_etl_executed",
        resource_type="dataset",
        resource_id=ds.id,
        details=etl_info,
        ip_address=get_client_ip(request),
    )
    return {"dataset": _serialize_dataset(ds), "etl": etl_info}


@router.get("")
def list_datasets(
    workspace_id: Optional[str] = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    user: User = Depends(require_permission("datasets:read")),
    db: Session = Depends(get_db),
):
    q = db.query(Dataset).filter(Dataset.organization_id == user.organization_id)
    if workspace_id:
        q = q.filter(Dataset.workspace_id == workspace_id)
    total = q.count()
    items = q.order_by(Dataset.created_at.desc()).offset(offset).limit(limit).all()
    return {"total": total, "items": [_serialize_dataset(d) for d in items]}


@router.get("/{dataset_id}")
def get_dataset_detail(
    dataset_id: str,
    user: User = Depends(require_permission("datasets:read")),
    db: Session = Depends(get_db),
):
    ds = get_org_dataset(db, dataset_id, user.organization_id)
    cols = db.query(DatasetColumn).filter(DatasetColumn.dataset_id == ds.id).all()
    return {
        **_serialize_dataset(ds),
        "columns": [
            {
                "column_name": c.column_name,
                "inferred_dtype": c.inferred_dtype,
                "semantic_role": c.semantic_role,
                "null_count": c.null_count,
                "null_pct": c.null_pct,
                "unique_count": c.unique_count,
                "stats": c.stats_json,
            }
            for c in cols
        ],
    }


@router.get("/{dataset_id}/preview")
def preview_dataset(
    dataset_id: str,
    stage: str = Query(default="auto", pattern="^(auto|raw|cleaned)$"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=100),
    user: User = Depends(require_permission("datasets:read")),
    db: Session = Depends(get_db),
):
    ds = get_org_dataset(db, dataset_id, user.organization_id)
    if stage == "cleaned" and not ds.cleaned_storage_path:
        raise HTTPException(status_code=400, detail="Cleaned version not yet generated for this dataset")
    prefer_cleaned = stage != "raw"
    df = load_dataset_dataframe(ds, prefer_cleaned=prefer_cleaned)

    total = len(df)
    start = (page - 1) * page_size
    end = start + page_size
    slice_df = df.iloc[start:end].copy()
    rows_clean = [
        {k: (None if pd.isna(v) else v) for k, v in rec.items()}
        for rec in slice_df.to_dict(orient="records")
    ]
    return {
        "dataset_id": ds.id,
        "stage_used": "cleaned" if (prefer_cleaned and ds.cleaned_storage_path) else "raw",
        "total_rows": total,
        "page": page,
        "page_size": page_size,
        "columns": list(df.columns),
        "rows": rows_clean,
    }


@router.get("/{dataset_id}/quality")
def get_quality_report(
    dataset_id: str,
    user: User = Depends(require_permission("datasets:read")),
    db: Session = Depends(get_db),
):
    ds = get_org_dataset(db, dataset_id, user.organization_id)
    reports = (
        db.query(DataQualityReport)
        .filter(DataQualityReport.dataset_id == ds.id)
        .order_by(DataQualityReport.created_at.asc())
        .all()
    )
    cols = db.query(DatasetColumn).filter(DatasetColumn.dataset_id == ds.id).all()

    before = next((r for r in reports if r.stage == "before_cleaning"), None)
    after = next((r for r in reversed(reports) if r.stage == "after_cleaning"), None)

    return {
        "dataset": _serialize_dataset(ds),
        "before_cleaning": _serialize_quality_report(before) if before else None,
        "after_cleaning": _serialize_quality_report(after) if after else None,
        "columns": [
            {
                "column_name": c.column_name,
                "inferred_dtype": c.inferred_dtype,
                "semantic_role": c.semantic_role,
                "null_count": c.null_count,
                "null_pct": c.null_pct,
                "unique_count": c.unique_count,
                "stats": c.stats_json,
            }
            for c in cols
        ],
    }


@router.post("/{dataset_id}/clean")
def clean_dataset(
    dataset_id: str,
    payload: CleanDatasetRequest,
    request: Request,
    user: User = Depends(require_permission("datasets:write")),
    db: Session = Depends(get_db),
):
    ds = get_org_dataset(db, dataset_id, user.organization_id)
    raw_df = load_dataset_dataframe(ds, prefer_cleaned=False)

    cleaned_df, operations, after_profile = clean_dataframe(
        raw_df,
        remove_duplicates=payload.remove_duplicates,
        handle_missing=payload.handle_missing,
        standardize_categories=payload.standardize_categories,
        handle_outliers=payload.handle_outliers,
        handle_invalid=payload.handle_invalid,
    )

    cleaned_rel_path = f"datasets/{user.organization_id}/{ds.id}/v{ds.version + 1}_cleaned.csv"
    cleaned_bytes = cleaned_df.to_csv(index=False).encode("utf-8")
    storage_backend.save_bytes(cleaned_rel_path, cleaned_bytes, content_type="text/csv")

    ds.cleaned_storage_path = cleaned_rel_path
    ds.version = ds.version + 1
    ds.row_count = after_profile["total_records"]
    ds.column_count = after_profile["total_columns"]
    ds.quality_score = after_profile["quality_score"]
    ds.status = "cleaned"
    ds.capabilities_json = after_profile["capabilities"]

    # Refresh column metadata to match cleaned dataset
    db.query(DatasetColumn).filter(DatasetColumn.dataset_id == ds.id).delete()
    for col_info in after_profile["columns"]:
        db.add(
            DatasetColumn(
                dataset_id=ds.id,
                column_name=col_info["column_name"],
                inferred_dtype=col_info["inferred_dtype"],
                semantic_role=col_info["semantic_role"],
                null_count=col_info["null_count"],
                null_pct=col_info["null_pct"],
                unique_count=col_info["unique_count"],
                stats_json=col_info["stats"],
            )
        )

    after_report = DataQualityReport(
        dataset_id=ds.id,
        organization_id=user.organization_id,
        stage="after_cleaning",
        total_records=after_profile["total_records"],
        total_columns=after_profile["total_columns"],
        missing_cells=after_profile["missing_cells"],
        duplicate_rows=after_profile["duplicate_rows"],
        outlier_count=after_profile["outlier_count"],
        invalid_records=after_profile["invalid_records"],
        quality_score=after_profile["quality_score"],
        operations_json=operations,
        summary_json={"consistency_checks": after_profile["consistency_checks"]},
    )
    db.add(after_report)
    db.commit()

    before_report = (
        db.query(DataQualityReport)
        .filter(DataQualityReport.dataset_id == ds.id, DataQualityReport.stage == "before_cleaning")
        .first()
    )

    log_audit(
        db,
        organization_id=user.organization_id,
        user_id=user.id,
        action="dataset.cleaned",
        resource_type="dataset",
        resource_id=ds.id,
        details={
            "new_version": ds.version,
            "before_score": before_report.quality_score if before_report else None,
            "after_score": after_report.quality_score,
            "operations": [o["step"] for o in operations],
        },
        ip_address=get_client_ip(request),
    )

    return {
        "dataset": _serialize_dataset(ds),
        "before_cleaning": _serialize_quality_report(before_report) if before_report else None,
        "after_cleaning": _serialize_quality_report(after_report),
    }


@router.get("/{dataset_id}/download")
def download_dataset(
    dataset_id: str,
    stage: str = Query(default="cleaned", pattern="^(raw|cleaned)$"),
    user: User = Depends(require_permission("datasets:read")),
    db: Session = Depends(get_db),
):
    ds = get_org_dataset(db, dataset_id, user.organization_id)
    path = ds.cleaned_storage_path if (stage == "cleaned" and ds.cleaned_storage_path) else ds.raw_storage_path
    content = storage_backend.read_bytes(path)
    safe_name = ds.name.replace(" ", "_").replace(":", "").lower()
    return Response(
        content=content,
        media_type="text/csv",
        headers={"Content-Disposition": f'attachment; filename="{safe_name}_{stage}.csv"'},
    )


def _serialize_dataset(ds: Dataset) -> dict:
    return {
        "id": ds.id,
        "organization_id": ds.organization_id,
        "workspace_id": ds.workspace_id,
        "name": ds.name,
        "source_type": ds.source_type,
        "dataset_domain": ds.dataset_domain,
        "version": ds.version,
        "has_cleaned_version": bool(ds.cleaned_storage_path),
        "row_count": ds.row_count,
        "column_count": ds.column_count,
        "file_size_bytes": ds.file_size_bytes,
        "quality_score": ds.quality_score,
        "status": ds.status,
        "capabilities": ds.capabilities_json,
        "created_at": ds.created_at,
    }


def _serialize_quality_report(r: DataQualityReport) -> dict:
    return {
        "id": r.id,
        "stage": r.stage,
        "total_records": r.total_records,
        "total_columns": r.total_columns,
        "missing_cells": r.missing_cells,
        "duplicate_rows": r.duplicate_rows,
        "outlier_count": r.outlier_count,
        "invalid_records": r.invalid_records,
        "quality_score": r.quality_score,
        "operations": r.operations_json,
        "summary": r.summary_json,
        "created_at": r.created_at,
    }
