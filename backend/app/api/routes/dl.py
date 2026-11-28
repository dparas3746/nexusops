from typing import Any, Dict, List, Literal, Optional
from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.api.deps import get_client_ip, require_permission
from app.api.routes.datasets import get_org_dataset, load_dataset_dataframe
from app.api.routes.ml import _serialize_experiment
from app.core.audit import log_audit
from app.core.database import get_db
from app.models.entities import AnomalyResult, ModelExperiment, ModelMetric, ModelVersion, PredictionJob, PredictionResult, User
from app.services.dl.trainer import (
    predict_with_dl_artifact,
    train_denoising_autoencoder,
    train_supervised_dl,
)
from app.services.ml.pipelines import run_supervised_ml

router = APIRouter(prefix="/dl", tags=["Deep Learning Engine (PyTorch)"])


class DLTrainRequest(BaseModel):
    dataset_id: str
    architecture: Literal["mlp", "tabnet", "denoising_autoencoder"] = "mlp"
    task_type: Literal["churn", "clv", "profitability", "anomaly"] = "churn"
    name: Optional[str] = None
    target_column: Optional[str] = None
    feature_columns: Optional[List[str]] = None
    hyperparams: Dict[str, Any] = Field(default_factory=dict)
    random_seed: int = 42


class DLPredictRequest(BaseModel):
    model_version_id: str
    dataset_id: Optional[str] = None
    records: Optional[List[Dict[str, Any]]] = None
    limit: int = Field(default=25, ge=1, le=200)


class DLBenchmarkRequest(BaseModel):
    dataset_id: str
    task_type: Literal["churn", "clv", "profitability"] = "churn"
    random_seed: int = 42


@router.post("/train", status_code=status.HTTP_201_CREATED)
def train_dl_model(
    payload: DLTrainRequest,
    request: Request,
    user: User = Depends(require_permission("dl:train")),
    db: Session = Depends(get_db),
):
    ds = get_org_dataset(db, payload.dataset_id, user.organization_id)
    df = load_dataset_dataframe(ds, prefer_cleaned=True)

    try:
        if payload.architecture == "denoising_autoencoder" or payload.task_type == "anomaly":
            res = train_denoising_autoencoder(
                df, org_id=user.organization_id, hyperparams=payload.hyperparams, random_seed=payload.random_seed
            )
        else:
            res = train_supervised_dl(
                df,
                org_id=user.organization_id,
                architecture=payload.architecture,
                task_type=payload.task_type,
                target_column=payload.target_column,
                feature_columns=payload.feature_columns,
                hyperparams=payload.hyperparams,
                random_seed=payload.random_seed,
            )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    exp = ModelExperiment(
        organization_id=user.organization_id,
        workspace_id=ds.workspace_id,
        dataset_id=ds.id,
        mlflow_experiment_id=res.get("mlflow_experiment_id"),
        mlflow_run_id=res.get("mlflow_run_id"),
        name=payload.name or f"PyTorch {res['algorithm'].upper()} • {res['task_type']}",
        paradigm="dl",
        task_type=res["task_type"],
        algorithm=res["algorithm"],
        target_column=res.get("target_column"),
        feature_columns_json=res.get("feature_columns", []),
        hyperparams_json=payload.hyperparams,
        random_seed=payload.random_seed,
        status="completed",
        training_duration_sec=res["duration_sec"],
        created_by=user.id,
    )
    db.add(exp)
    db.flush()

    mv = ModelVersion(
        experiment_id=exp.id,
        organization_id=user.organization_id,
        version_number=1,
        artifact_path=res["artifact_path"],
        preprocessor_path=res.get("preprocessor_path"),
        framework="pytorch",
        stage="staging",
        inference_latency_ms=res["inference_latency_ms"],
    )
    db.add(mv)
    db.flush()

    for m in res["metrics"]:
        db.add(
            ModelMetric(
                model_version_id=mv.id,
                split=m["split"],
                metric_name=m["metric_name"],
                metric_value=m["metric_value"],
                details_json=m.get("details", {}),
            )
        )

    if "anomaly_records" in res:
        for rec in res["anomaly_records"]:
            db.add(
                AnomalyResult(
                    organization_id=user.organization_id,
                    dataset_id=ds.id,
                    experiment_id=exp.id,
                    record_ref=rec["record_ref"],
                    detector=rec["detector"],
                    anomaly_score=rec["anomaly_score"],
                    threshold=rec["threshold"],
                    is_anomaly=rec["is_anomaly"],
                    contributing_features_json=rec["contributing_features"],
                    explanation_text=rec["explanation_text"],
                )
            )

    db.commit()
    db.refresh(exp)
    db.refresh(mv)

    log_audit(
        db,
        organization_id=user.organization_id,
        user_id=user.id,
        action="dl.model_trained",
        resource_type="model_experiment",
        resource_id=exp.id,
        details={"architecture": exp.algorithm, "task_type": exp.task_type, "duration_sec": exp.training_duration_sec},
        ip_address=get_client_ip(request),
    )

    out = _serialize_experiment(exp, mv, res["metrics"])
    if "anomaly_records" in res:
        out["anomaly_preview"] = res["anomaly_records"][:30]
    return out


@router.get("/experiments")
def list_dl_experiments(
    dataset_id: Optional[str] = Query(default=None),
    user: User = Depends(require_permission("analytics:read")),
    db: Session = Depends(get_db),
):
    q = db.query(ModelExperiment).filter(
        ModelExperiment.organization_id == user.organization_id,
        ModelExperiment.paradigm == "dl",
    )
    if dataset_id:
        q = q.filter(ModelExperiment.dataset_id == dataset_id)
    exps = q.order_by(ModelExperiment.created_at.desc()).limit(100).all()

    items = []
    for e in exps:
        mv = db.query(ModelVersion).filter(ModelVersion.experiment_id == e.id).first()
        metrics = db.query(ModelMetric).filter(ModelMetric.model_version_id == mv.id).all() if mv else []
        items.append(
            _serialize_experiment(
                e,
                mv,
                [{"split": m.split, "metric_name": m.metric_name, "metric_value": m.metric_value, "details": m.details_json} for m in metrics],
            )
        )
    return {"items": items}


@router.get("/experiments/{experiment_id}")
def get_dl_experiment(
    experiment_id: str,
    user: User = Depends(require_permission("analytics:read")),
    db: Session = Depends(get_db),
):
    exp = (
        db.query(ModelExperiment)
        .filter(ModelExperiment.id == experiment_id, ModelExperiment.organization_id == user.organization_id)
        .first()
    )
    if not exp:
        raise HTTPException(status_code=404, detail="DL experiment not found")
    mv = db.query(ModelVersion).filter(ModelVersion.experiment_id == exp.id).first()
    metrics = db.query(ModelMetric).filter(ModelMetric.model_version_id == mv.id).all() if mv else []
    return _serialize_experiment(
        exp,
        mv,
        [{"split": m.split, "metric_name": m.metric_name, "metric_value": m.metric_value, "details": m.details_json} for m in metrics],
    )


@router.post("/predict")
def predict_dl(
    payload: DLPredictRequest,
    user: User = Depends(require_permission("dl:predict")),
    db: Session = Depends(get_db),
):
    mv = (
        db.query(ModelVersion)
        .filter(ModelVersion.id == payload.model_version_id, ModelVersion.organization_id == user.organization_id)
        .first()
    )
    if not mv or mv.framework != "pytorch":
        raise HTTPException(status_code=404, detail="PyTorch model version not found")
    exp = db.query(ModelExperiment).filter(ModelExperiment.id == mv.experiment_id).first()

    records = payload.records
    ds_id = payload.dataset_id or (exp.dataset_id if exp else None)
    if not records:
        if not ds_id:
            raise HTTPException(status_code=400, detail="Either records or dataset_id is required")
        ds = get_org_dataset(db, ds_id, user.organization_id)
        df = load_dataset_dataframe(ds, prefer_cleaned=True)
        records = df.head(payload.limit).to_dict(orient="records")

    result = predict_with_dl_artifact(mv.artifact_path, mv.preprocessor_path or "", records)

    job = PredictionJob(
        organization_id=user.organization_id,
        model_version_id=mv.id,
        dataset_id=ds_id,
        row_count=len(result["predictions"]),
        status="completed",
        created_by=user.id,
    )
    db.add(job)
    db.flush()
    for p in result["predictions"][:100]:
        db.add(
            PredictionResult(
                prediction_job_id=job.id,
                entity_id=str(p["row_index"]),
                predicted_value=p["predicted_value"],
                predicted_label=p["predicted_label"],
                probability=p["probability"],
                risk_tier=p["risk_tier"],
            )
        )
    db.commit()
    return {"prediction_job_id": job.id, "model_version_id": mv.id, **result}


@router.get("/models")
def list_dl_models(
    user: User = Depends(require_permission("analytics:read")),
    db: Session = Depends(get_db),
):
    mvs = (
        db.query(ModelVersion)
        .filter(ModelVersion.organization_id == user.organization_id, ModelVersion.framework == "pytorch")
        .order_by(ModelVersion.created_at.desc())
        .all()
    )
    items = []
    for mv in mvs:
        exp = db.query(ModelExperiment).filter(ModelExperiment.id == mv.experiment_id).first()
        metrics = db.query(ModelMetric).filter(ModelMetric.model_version_id == mv.id).all()
        items.append(
            {
                "model_version_id": mv.id,
                "experiment_id": mv.experiment_id,
                "name": exp.name if exp else "PyTorch Model",
                "architecture": exp.algorithm if exp else "",
                "task_type": exp.task_type if exp else "",
                "stage": mv.stage,
                "inference_latency_ms": mv.inference_latency_ms,
                "training_duration_sec": exp.training_duration_sec if exp else 0.0,
                "test_metrics": {m.metric_name: m.metric_value for m in metrics if m.split in ("test", "validation", "full")},
                "created_at": mv.created_at,
            }
        )
    return {"items": items}


@router.get("/compare")
def compare_dl_vs_ml(
    dataset_id: Optional[str] = Query(default=None),
    task_type: Optional[str] = Query(default=None),
    user: User = Depends(require_permission("analytics:read")),
    db: Session = Depends(get_db),
):
    q = db.query(ModelExperiment).filter(ModelExperiment.organization_id == user.organization_id)
    if dataset_id:
        q = q.filter(ModelExperiment.dataset_id == dataset_id)
    if task_type:
        q = q.filter(ModelExperiment.task_type == task_type)
    exps = q.order_by(ModelExperiment.created_at.desc()).all()

    rows = []
    for e in exps:
        mv = db.query(ModelVersion).filter(ModelVersion.experiment_id == e.id).first()
        if not mv:
            continue
        metrics = db.query(ModelMetric).filter(ModelMetric.model_version_id == mv.id).all()
        test_m = {m.metric_name: m.metric_value for m in metrics if m.split in ("test", "full")}
        rows.append(
            {
                "experiment_id": e.id,
                "model_version_id": mv.id,
                "name": e.name,
                "paradigm": e.paradigm,
                "framework": mv.framework,
                "task_type": e.task_type,
                "algorithm": e.algorithm,
                "training_duration_sec": e.training_duration_sec,
                "inference_latency_ms": mv.inference_latency_ms,
                "metrics": test_m,
                "created_at": e.created_at,
            }
        )
    return {"items": rows}


@router.post("/benchmark")
def run_honest_benchmark(
    payload: DLBenchmarkRequest,
    user: User = Depends(require_permission("dl:train")),
    db: Session = Depends(get_db),
):
    """Run an apples-to-apples benchmark comparing MLP, TabNet, XGBoost, and Random Forest on the exact same split."""
    ds = get_org_dataset(db, payload.dataset_id, user.organization_id)
    df = load_dataset_dataframe(ds, prefer_cleaned=True)

    results = []
    try:
        for arch in ("mlp", "tabnet"):
            r = train_supervised_dl(
                df,
                org_id=user.organization_id,
                architecture=arch,
                task_type=payload.task_type,
                hyperparams={"epochs": 20},
                random_seed=payload.random_seed,
            )
            results.append(
                {
                    "model": arch.upper(),
                    "paradigm": "dl",
                    "training_duration_sec": r["duration_sec"],
                    "inference_latency_ms": r["inference_latency_ms"],
                    "metrics": {m["metric_name"]: m["metric_value"] for m in r["metrics"] if m["split"] == "test"},
                }
            )
        for algo in ("xgboost", "random_forest"):
            r = run_supervised_ml(
                df,
                org_id=user.organization_id,
                task_type=payload.task_type,
                algorithm=algo,
                random_seed=payload.random_seed,
            )
            results.append(
                {
                    "model": algo.replace("_", " ").title(),
                    "paradigm": "ml",
                    "training_duration_sec": r["duration_sec"],
                    "inference_latency_ms": r["inference_latency_ms"],
                    "metrics": {m["metric_name"]: m["metric_value"] for m in r["metrics"] if m["split"] == "test"},
                }
            )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    return {
        "task_type": payload.task_type,
        "random_seed": payload.random_seed,
        "note": "All 4 models were evaluated on identical stratified train/validation/test splits without target leakage.",
        "results": results,
    }
