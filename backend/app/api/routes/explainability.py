from typing import Any, Dict, Optional
from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.api.deps import require_permission
from app.api.routes.datasets import get_org_dataset, load_dataset_dataframe
from app.core.database import get_db
from app.models.entities import ModelExperiment, ModelVersion, User
from app.services.explainability.shap_service import compute_global_shap, compute_local_shap

router = APIRouter(prefix="/explainability", tags=["Explainable AI (SHAP)"])


class ShapRequest(BaseModel):
    model_version_id: str
    dataset_id: Optional[str] = None
    record_index: int = 0
    record: Optional[Dict[str, Any]] = None
    sample_size: int = 60


def _validate_explainable_model(db: Session, model_version_id: str, org_id: str):
    mv = (
        db.query(ModelVersion)
        .filter(ModelVersion.id == model_version_id, ModelVersion.organization_id == org_id)
        .first()
    )
    if not mv:
        raise HTTPException(status_code=404, detail="Model version not found")
    exp = db.query(ModelExperiment).filter(ModelExperiment.id == mv.experiment_id).first()
    if not exp or exp.task_type in ("segmentation", "anomaly"):
        raise HTTPException(
            status_code=400,
            detail="SHAP feature attribution is supported for supervised models (churn, clv, profitability).",
        )
    return mv, exp


@router.get("/global/{model_version_id}")
def get_global_shap(
    model_version_id: str,
    sample_size: int = Query(default=60, ge=10, le=200),
    user: User = Depends(require_permission("explainability:read")),
    db: Session = Depends(get_db),
):
    mv, exp = _validate_explainable_model(db, model_version_id, user.organization_id)
    ds = get_org_dataset(db, exp.dataset_id, user.organization_id)
    df = load_dataset_dataframe(ds, prefer_cleaned=True)
    res = compute_global_shap(mv.artifact_path, mv.preprocessor_path or "", mv.framework, df, sample_size=sample_size)
    return {
        "model_version_id": mv.id,
        "model_name": exp.name,
        "algorithm": exp.algorithm,
        "framework": mv.framework,
        "task_type": exp.task_type,
        **res,
    }


@router.post("/local/{model_version_id}")
def get_local_shap(
    model_version_id: str,
    record_index: int = Query(default=0, ge=0),
    record: Optional[Dict[str, Any]] = None,
    user: User = Depends(require_permission("explainability:read")),
    db: Session = Depends(get_db),
):
    mv, exp = _validate_explainable_model(db, model_version_id, user.organization_id)
    ds = get_org_dataset(db, exp.dataset_id, user.organization_id)
    df = load_dataset_dataframe(ds, prefer_cleaned=True)

    target_record = record
    if not target_record:
        idx = min(record_index, max(len(df) - 1, 0))
        target_record = df.iloc[idx].to_dict()

    res = compute_local_shap(mv.artifact_path, mv.preprocessor_path or "", mv.framework, target_record)
    return {
        "model_version_id": mv.id,
        "model_name": exp.name,
        "record_index": record_index,
        **res,
    }


@router.post("/shap")
def run_full_shap(
    payload: ShapRequest,
    user: User = Depends(require_permission("explainability:read")),
    db: Session = Depends(get_db),
):
    mv, exp = _validate_explainable_model(db, payload.model_version_id, user.organization_id)
    ds_id = payload.dataset_id or exp.dataset_id
    ds = get_org_dataset(db, ds_id, user.organization_id)
    df = load_dataset_dataframe(ds, prefer_cleaned=True)

    global_res = compute_global_shap(
        mv.artifact_path, mv.preprocessor_path or "", mv.framework, df, sample_size=payload.sample_size
    )
    target_record = payload.record or df.iloc[min(payload.record_index, max(len(df) - 1, 0))].to_dict()
    local_res = compute_local_shap(mv.artifact_path, mv.preprocessor_path or "", mv.framework, target_record)

    return {
        "model_version_id": mv.id,
        "model_name": exp.name,
        "algorithm": exp.algorithm,
        "framework": mv.framework,
        "task_type": exp.task_type,
        "global": global_res,
        "local": local_res,
    }

