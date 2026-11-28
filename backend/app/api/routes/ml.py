from typing import Any, Dict, List, Literal, Optional
from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.api.deps import get_client_ip, get_current_user, require_permission
from app.api.routes.datasets import get_org_dataset, load_dataset_dataframe
from app.core.audit import log_audit
from app.core.database import get_db
from app.models.entities import (
    AnomalyResult,
    CustomerSegment,
    ModelExperiment,
    ModelMetric,
    ModelVersion,
    PredictionJob,
    PredictionResult,
    User,
)
from app.services.ml.pipelines import (
    run_anomaly_detection,
    run_customer_segmentation,
    run_supervised_ml,
)
from app.services.ml.predictor import predict_with_ml_artifact

router = APIRouter(tags=["Machine Learning & Model Registry"])


class MLTrainRequest(BaseModel):
    dataset_id: str
    task_type: Literal["segmentation", "churn", "clv", "anomaly", "profitability"]
    algorithm: str = "xgboost"
    name: Optional[str] = None
    target_column: Optional[str] = None
    feature_columns: Optional[List[str]] = None
    hyperparams: Dict[str, Any] = Field(default_factory=dict)
    random_seed: int = 42


class MLPredictRequest(BaseModel):
    model_version_id: str
    dataset_id: Optional[str] = None
    records: Optional[List[Dict[str, Any]]] = None
    limit: int = Field(default=25, ge=1, le=200)


class StageUpdateRequest(BaseModel):
    stage: Literal["staging", "production", "archived"]


@router.post("/ml/train", status_code=status.HTTP_201_CREATED)
def train_ml_model(
    payload: MLTrainRequest,
    request: Request,
    user: User = Depends(require_permission("ml:train")),
    db: Session = Depends(get_db),
):
    ds = get_org_dataset(db, payload.dataset_id, user.organization_id)
    df = load_dataset_dataframe(ds, prefer_cleaned=True)

    try:
        if payload.task_type == "segmentation":
            algo = payload.algorithm if payload.algorithm in ("kmeans", "hierarchical") else "kmeans"
            k = int(payload.hyperparams.get("n_clusters", 4))
            res = run_customer_segmentation(df, user.organization_id, n_clusters=k, algorithm=algo, random_seed=payload.random_seed)
        elif payload.task_type == "anomaly":
            contam = float(payload.hyperparams.get("contamination", 0.03))
            res = run_anomaly_detection(df, user.organization_id, contamination=contam, random_seed=payload.random_seed)
        else:
            res = run_supervised_ml(
                df,
                org_id=user.organization_id,
                task_type=payload.task_type,
                algorithm=payload.algorithm,
                target_column=payload.target_column,
                feature_columns=payload.feature_columns,
                hyperparams=payload.hyperparams,
                random_seed=payload.random_seed,
            )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    exp_name = payload.name or f"{payload.task_type.upper()} • {res['algorithm']}"
    exp = ModelExperiment(
        organization_id=user.organization_id,
        workspace_id=ds.workspace_id,
        dataset_id=ds.id,
        mlflow_experiment_id=res.get("mlflow_experiment_id"),
        mlflow_run_id=res.get("mlflow_run_id"),
        name=exp_name,
        paradigm="ml",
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
        framework=res["framework"],
        stage="staging",
        inference_latency_ms=res.get("inference_latency_ms", 0.0),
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

    if payload.task_type == "segmentation" and "segments_df" in res:
        seg_df = res["segments_df"]
        cust_col = seg_df.columns[0]
        for _, r in seg_df.head(1000).iterrows():
            db.add(
                CustomerSegment(
                    organization_id=user.organization_id,
                    dataset_id=ds.id,
                    experiment_id=exp.id,
                    customer_key=str(r[cust_col]),
                    cluster_id=int(r["cluster_id"]),
                    segment_label=str(r["segment_label"]),
                    total_spend=float(r["total_spend"]),
                    order_count=int(r["order_count"]),
                    avg_order_value=float(r["avg_order_value"]),
                    estimated_profit=float(r["estimated_profit"]),
                    pca_x=float(r["pca_x"]),
                    pca_y=float(r["pca_y"]),
                )
            )

    if payload.task_type == "anomaly" and "anomaly_records" in res:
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
        action="ml.model_trained",
        resource_type="model_experiment",
        resource_id=exp.id,
        details={"task_type": exp.task_type, "algorithm": exp.algorithm, "dataset_id": ds.id},
        ip_address=get_client_ip(request),
    )

    extra = {}
    if "cluster_profiles" in res:
        extra["cluster_profiles"] = res["cluster_profiles"]
        extra["pca_explained_variance"] = res.get("pca_explained_variance", [])
    if "anomaly_records" in res:
        extra["anomaly_preview"] = res["anomaly_records"][:30]

    return {**_serialize_experiment(exp, mv, res["metrics"]), **extra}


@router.get("/ml/experiments")
def list_ml_experiments(
    dataset_id: Optional[str] = Query(default=None),
    task_type: Optional[str] = Query(default=None),
    user: User = Depends(require_permission("analytics:read")),
    db: Session = Depends(get_db),
):
    q = db.query(ModelExperiment).filter(
        ModelExperiment.organization_id == user.organization_id,
        ModelExperiment.paradigm == "ml",
    )
    if dataset_id:
        q = q.filter(ModelExperiment.dataset_id == dataset_id)
    if task_type:
        q = q.filter(ModelExperiment.task_type == task_type)
    exps = q.order_by(ModelExperiment.created_at.desc()).limit(100).all()

    items = []
    for e in exps:
        mv = db.query(ModelVersion).filter(ModelVersion.experiment_id == e.id).first()
        metrics = db.query(ModelMetric).filter(ModelMetric.model_version_id == mv.id).all() if mv else []
        items.append(_serialize_experiment(e, mv, [{"split": m.split, "metric_name": m.metric_name, "metric_value": m.metric_value, "details": m.details_json} for m in metrics]))
    return {"items": items}


@router.get("/ml/experiments/{experiment_id}")
def get_ml_experiment(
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
        raise HTTPException(status_code=404, detail="Experiment not found")
    mv = db.query(ModelVersion).filter(ModelVersion.experiment_id == exp.id).first()
    metrics = db.query(ModelMetric).filter(ModelMetric.model_version_id == mv.id).all() if mv else []
    return _serialize_experiment(
        exp, mv, [{"split": m.split, "metric_name": m.metric_name, "metric_value": m.metric_value, "details": m.details_json} for m in metrics]
    )


@router.post("/ml/predict")
def predict_ml(
    payload: MLPredictRequest,
    user: User = Depends(require_permission("ml:predict")),
    db: Session = Depends(get_db),
):
    mv = (
        db.query(ModelVersion)
        .filter(ModelVersion.id == payload.model_version_id, ModelVersion.organization_id == user.organization_id)
        .first()
    )
    if not mv:
        raise HTTPException(status_code=404, detail="Model version not found in your organization")
    exp = db.query(ModelExperiment).filter(ModelExperiment.id == mv.experiment_id).first()
    if not exp or exp.paradigm != "ml" or exp.task_type in ("segmentation", "anomaly"):
        raise HTTPException(status_code=400, detail="Predictions are supported for supervised ML models (churn, clv, profitability).")

    records = payload.records
    ds_id = payload.dataset_id or exp.dataset_id
    if not records:
        ds = get_org_dataset(db, ds_id, user.organization_id)
        df = load_dataset_dataframe(ds, prefer_cleaned=True)
        records = df.head(payload.limit).to_dict(orient="records")

    result = predict_with_ml_artifact(mv.artifact_path, mv.preprocessor_path or "", records)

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


@router.get("/ml/compare")
def compare_ml_models(
    dataset_id: Optional[str] = Query(default=None),
    task_type: Optional[str] = Query(default=None),
    user: User = Depends(require_permission("analytics:read")),
    db: Session = Depends(get_db),
):
    q = db.query(ModelExperiment).filter(
        ModelExperiment.organization_id == user.organization_id,
        ModelExperiment.paradigm == "ml",
    )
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
        test_metrics = {m.metric_name: m.metric_value for m in metrics if m.split in ("test", "full")}
        rows.append(
            {
                "experiment_id": e.id,
                "model_version_id": mv.id,
                "name": e.name,
                "task_type": e.task_type,
                "algorithm": e.algorithm,
                "training_duration_sec": e.training_duration_sec,
                "inference_latency_ms": mv.inference_latency_ms,
                "metrics": test_metrics,
                "created_at": e.created_at,
            }
        )
    return {"items": rows}


@router.get("/ml/segments/{experiment_id}")
def get_segments(
    experiment_id: str,
    user: User = Depends(require_permission("analytics:read")),
    db: Session = Depends(get_db),
):
    rows = (
        db.query(CustomerSegment)
        .filter(CustomerSegment.experiment_id == experiment_id, CustomerSegment.organization_id == user.organization_id)
        .all()
    )
    if not rows:
        raise HTTPException(status_code=404, detail="No segmentation records found for this experiment")

    summary_map: Dict[str, Dict[str, Any]] = {}
    points = []
    for r in rows:
        s = summary_map.setdefault(
            r.segment_label,
            {"cluster_id": r.cluster_id, "segment_label": r.segment_label, "count": 0, "total_spend": 0.0, "total_orders": 0},
        )
        s["count"] += 1
        s["total_spend"] += r.total_spend
        s["total_orders"] += r.order_count
        if len(points) < 400:
            points.append(
                {
                    "customer_key": r.customer_key,
                    "cluster_id": r.cluster_id,
                    "segment_label": r.segment_label,
                    "total_spend": round(r.total_spend, 2),
                    "order_count": r.order_count,
                    "pca_x": r.pca_x,
                    "pca_y": r.pca_y,
                }
            )
    profiles = [
        {
            "cluster_id": v["cluster_id"],
            "segment_label": v["segment_label"],
            "customer_count": v["count"],
            "mean_spend": round(v["total_spend"] / max(v["count"], 1), 2),
            "mean_orders": round(v["total_orders"] / max(v["count"], 1), 2),
        }
        for v in summary_map.values()
    ]
    return {"profiles": profiles, "points": points}


@router.get("/ml/anomalies/{experiment_id}")
def get_anomalies(
    experiment_id: str,
    only_flagged: bool = Query(default=False),
    user: User = Depends(require_permission("analytics:read")),
    db: Session = Depends(get_db),
):
    q = db.query(AnomalyResult).filter(
        AnomalyResult.experiment_id == experiment_id,
        AnomalyResult.organization_id == user.organization_id,
    )
    if only_flagged:
        q = q.filter(AnomalyResult.is_anomaly.is_(True))
    rows = q.order_by(AnomalyResult.anomaly_score.desc()).limit(200).all()
    return {
        "items": [
            {
                "id": r.id,
                "record_ref": r.record_ref,
                "detector": r.detector,
                "anomaly_score": r.anomaly_score,
                "threshold": r.threshold,
                "is_anomaly": r.is_anomaly,
                "contributing_features": r.contributing_features_json,
                "explanation_text": r.explanation_text,
            }
            for r in rows
        ]
    }


@router.get("/registry/models")
def list_registry_models(
    user: User = Depends(require_permission("analytics:read")),
    db: Session = Depends(get_db),
):
    mvs = (
        db.query(ModelVersion)
        .filter(ModelVersion.organization_id == user.organization_id)
        .order_by(ModelVersion.created_at.desc())
        .all()
    )
    items = []
    for mv in mvs:
        exp = db.query(ModelExperiment).filter(ModelExperiment.id == mv.experiment_id).first()
        metrics = db.query(ModelMetric).filter(ModelMetric.model_version_id == mv.id).all()
        test_m = {m.metric_name: m.metric_value for m in metrics if m.split in ("test", "full")}
        items.append(
            {
                "model_version_id": mv.id,
                "experiment_id": mv.experiment_id,
                "name": exp.name if exp else "Model",
                "paradigm": exp.paradigm if exp else "ml",
                "task_type": exp.task_type if exp else "",
                "algorithm": exp.algorithm if exp else "",
                "framework": mv.framework,
                "version_number": mv.version_number,
                "stage": mv.stage,
                "mlflow_run_id": exp.mlflow_run_id if exp else None,
                "training_duration_sec": exp.training_duration_sec if exp else 0.0,
                "inference_latency_ms": mv.inference_latency_ms,
                "metrics": test_m,
                "created_at": mv.created_at,
            }
        )
    return {"items": items}


@router.patch("/registry/models/{model_version_id}/stage")
def update_model_stage(
    model_version_id: str,
    payload: StageUpdateRequest,
    user: User = Depends(require_permission("registry:promote")),
    db: Session = Depends(get_db),
):
    mv = (
        db.query(ModelVersion)
        .filter(ModelVersion.id == model_version_id, ModelVersion.organization_id == user.organization_id)
        .first()
    )
    if not mv:
        raise HTTPException(status_code=404, detail="Model version not found")
    mv.stage = payload.stage
    db.commit()
    return {"model_version_id": mv.id, "stage": mv.stage}


def _serialize_experiment(exp: ModelExperiment, mv: Optional[ModelVersion], metrics: list) -> dict:
    return {
        "experiment_id": exp.id,
        "model_version_id": mv.id if mv else None,
        "dataset_id": exp.dataset_id,
        "name": exp.name,
        "paradigm": exp.paradigm,
        "task_type": exp.task_type,
        "algorithm": exp.algorithm,
        "framework": mv.framework if mv else None,
        "target_column": exp.target_column,
        "feature_columns": exp.feature_columns_json,
        "hyperparams": exp.hyperparams_json,
        "random_seed": exp.random_seed,
        "mlflow_experiment_id": exp.mlflow_experiment_id,
        "mlflow_run_id": exp.mlflow_run_id,
        "training_duration_sec": exp.training_duration_sec,
        "inference_latency_ms": mv.inference_latency_ms if mv else 0.0,
        "stage": mv.stage if mv else "staging",
        "metrics": metrics,
        "created_at": exp.created_at,
    }

