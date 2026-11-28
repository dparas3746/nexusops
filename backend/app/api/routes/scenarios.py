from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.api.deps import get_client_ip, require_permission
from app.api.routes.datasets import get_org_dataset, load_dataset_dataframe
from app.core.audit import log_audit
from app.core.database import get_db
from app.models.entities import ModelExperiment, ModelVersion, ScenarioRun, User
from app.services.scenarios.simulator import run_business_scenario

router = APIRouter(prefix="/scenarios", tags=["Business Scenario Simulator"])


class ScenarioSimulateRequest(BaseModel):
    dataset_id: str
    name: str = Field(default="What-If Business Scenario", max_length=200)
    price_change_pct: float = Field(default=0.0, ge=-50.0, le=100.0)
    discount_delta_pct: float = Field(default=0.0, ge=-40.0, le=50.0)
    operating_cost_change_pct: float = Field(default=0.0, ge=-50.0, le=100.0)
    marketing_budget_change_pct: float = Field(default=0.0, ge=-80.0, le=200.0)
    inventory_change_pct: float = Field(default=0.0, ge=-70.0, le=200.0)
    cac_change_pct: float = Field(default=0.0, ge=-60.0, le=150.0)
    model_version_id: Optional[str] = None


@router.post("/simulate")
def simulate_scenario(
    payload: ScenarioSimulateRequest,
    request: Request,
    user: User = Depends(require_permission("scenarios:run")),
    db: Session = Depends(get_db),
):
    ds = get_org_dataset(db, payload.dataset_id, user.organization_id)
    df = load_dataset_dataframe(ds, prefer_cleaned=True)

    mv = None
    exp = None
    if payload.model_version_id:
        mv = (
            db.query(ModelVersion)
            .filter(ModelVersion.id == payload.model_version_id, ModelVersion.organization_id == user.organization_id)
            .first()
        )
        if mv:
            exp = db.query(ModelExperiment).filter(ModelExperiment.id == mv.experiment_id).first()

    try:
        res = run_business_scenario(
            df,
            price_change_pct=payload.price_change_pct,
            discount_delta_pct=payload.discount_delta_pct,
            operating_cost_change_pct=payload.operating_cost_change_pct,
            marketing_budget_change_pct=payload.marketing_budget_change_pct,
            inventory_change_pct=payload.inventory_change_pct,
            cac_change_pct=payload.cac_change_pct,
            model_artifact_path=mv.artifact_path if mv else None,
            model_prep_path=mv.preprocessor_path if mv else None,
            model_framework=mv.framework if mv else None,
            model_task_type=exp.task_type if exp else None,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    assumptions = {
        "price_change_pct": payload.price_change_pct,
        "discount_delta_pct": payload.discount_delta_pct,
        "operating_cost_change_pct": payload.operating_cost_change_pct,
        "marketing_budget_change_pct": payload.marketing_budget_change_pct,
        "inventory_change_pct": payload.inventory_change_pct,
        "cac_change_pct": payload.cac_change_pct,
    }
    run = ScenarioRun(
        organization_id=user.organization_id,
        workspace_id=ds.workspace_id,
        dataset_id=ds.id,
        name=payload.name,
        assumptions_json=assumptions,
        baseline_kpis_json=res["baseline_kpis"],
        simulated_kpis_json=res["simulated_kpis"],
        delta_json=res["delta"],
        model_version_id=mv.id if mv else None,
        created_by=user.id,
    )
    db.add(run)
    db.commit()
    db.refresh(run)

    log_audit(
        db,
        organization_id=user.organization_id,
        user_id=user.id,
        action="scenario.simulated",
        resource_type="scenario_run",
        resource_id=run.id,
        details={"name": run.name, "profit_delta": res["delta"]["profit_delta"]},
        ip_address=get_client_ip(request),
    )
    return {"id": run.id, "name": run.name, "assumptions": assumptions, **res}


@router.get("/runs")
def list_scenario_runs(
    limit: int = Query(default=30, ge=1, le=100),
    user: User = Depends(require_permission("analytics:read")),
    db: Session = Depends(get_db),
):
    runs = (
        db.query(ScenarioRun)
        .filter(ScenarioRun.organization_id == user.organization_id)
        .order_by(ScenarioRun.created_at.desc())
        .limit(limit)
        .all()
    )
    return {
        "items": [
            {
                "id": r.id,
                "dataset_id": r.dataset_id,
                "name": r.name,
                "assumptions": r.assumptions_json,
                "baseline_kpis": r.baseline_kpis_json,
                "simulated_kpis": r.simulated_kpis_json,
                "delta": r.delta_json,
                "created_at": r.created_at,
            }
            for r in runs
        ]
    }

