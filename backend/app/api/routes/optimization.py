from typing import Dict, Optional
from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.api.deps import get_client_ip, require_permission
from app.api.routes.datasets import get_org_dataset, load_dataset_dataframe
from app.core.audit import log_audit
from app.core.database import get_db
from app.models.entities import OptimizationRun, User
from app.services.optimization.or_engine import (
    optimize_budget_allocation,
    optimize_business_resources,
    optimize_inventory_reorder,
    optimize_product_profitability,
    optimize_retention_budget,
)

router = APIRouter(prefix="/optimization", tags=["Decision Optimization (OR-Tools)"])


class AllocationOptRequest(BaseModel):
    dataset_id: str
    total_budget: float = Field(default=1_000_000.0, gt=0)
    min_share_pct: float = Field(default=8.0, ge=0, le=50)
    max_share_pct: float = Field(default=45.0, ge=5, le=100)
    priority_weights: Optional[Dict[str, float]] = None


class InventoryOptRequest(BaseModel):
    dataset_id: str
    reorder_budget: float = Field(default=250_000.0, gt=0)
    max_warehouse_units: int = Field(default=2000, ge=10)


def _save_run(db: Session, user: User, ds, opt_type: str, constraints: dict, res: dict, ip: str) -> dict:
    run = OptimizationRun(
        organization_id=user.organization_id,
        workspace_id=ds.workspace_id,
        dataset_id=ds.id,
        optimization_type=opt_type,
        constraints_json=constraints,
        current_allocation_json=res.get("current_allocation", {}),
        recommended_allocation_json=res.get("recommended_allocation", {}),
        objective_value=float(res.get("objective_value", 0.0)),
        solver_status=res.get("solver_status", "OPTIMAL"),
        estimated_impact_json={
            "estimated_uplift_value": res.get("estimated_uplift_value"),
            "estimated_uplift_pct": res.get("estimated_uplift_pct"),
            "constraint_satisfaction": res.get("constraint_satisfaction"),
        },
        created_by=user.id,
    )
    db.add(run)
    db.commit()
    db.refresh(run)

    log_audit(
        db,
        organization_id=user.organization_id,
        user_id=user.id,
        action=f"optimization.{opt_type}",
        resource_type="optimization_run",
        resource_id=run.id,
        details={"objective_value": run.objective_value, "solver_status": run.solver_status},
        ip_address=ip,
    )
    return {"run_id": run.id, **res}


@router.post("/budget")
def run_budget_optimization(
    payload: AllocationOptRequest,
    request: Request,
    user: User = Depends(require_permission("optimization:run")),
    db: Session = Depends(get_db),
):
    ds = get_org_dataset(db, payload.dataset_id, user.organization_id)
    df = load_dataset_dataframe(ds, prefer_cleaned=True)
    try:
        res = optimize_budget_allocation(
            df,
            total_budget=payload.total_budget,
            min_share_pct=payload.min_share_pct,
            max_share_pct=payload.max_share_pct,
            priority_weights=payload.priority_weights,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    return _save_run(db, user, ds, "budget_allocation", payload.model_dump(), res, get_client_ip(request))


@router.post("/profitability")
def run_profitability_optimization(
    payload: AllocationOptRequest,
    request: Request,
    user: User = Depends(require_permission("optimization:run")),
    db: Session = Depends(get_db),
):
    ds = get_org_dataset(db, payload.dataset_id, user.organization_id)
    df = load_dataset_dataframe(ds, prefer_cleaned=True)
    try:
        res = optimize_product_profitability(
            df, total_budget=payload.total_budget, min_share_pct=payload.min_share_pct, max_share_pct=payload.max_share_pct
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    return _save_run(db, user, ds, "product_profitability", payload.model_dump(), res, get_client_ip(request))


@router.post("/inventory")
def run_inventory_optimization(
    payload: InventoryOptRequest,
    request: Request,
    user: User = Depends(require_permission("optimization:run")),
    db: Session = Depends(get_db),
):
    ds = get_org_dataset(db, payload.dataset_id, user.organization_id)
    df = load_dataset_dataframe(ds, prefer_cleaned=True)
    try:
        res = optimize_inventory_reorder(
            df, reorder_budget=payload.reorder_budget, max_warehouse_units=payload.max_warehouse_units
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    return _save_run(db, user, ds, "inventory_reorder", payload.model_dump(), res, get_client_ip(request))


@router.post("/retention")
def run_retention_optimization(
    payload: AllocationOptRequest,
    request: Request,
    user: User = Depends(require_permission("optimization:run")),
    db: Session = Depends(get_db),
):
    ds = get_org_dataset(db, payload.dataset_id, user.organization_id)
    df = load_dataset_dataframe(ds, prefer_cleaned=True)
    try:
        res = optimize_retention_budget(
            df, total_budget=payload.total_budget, min_share_pct=payload.min_share_pct, max_share_pct=payload.max_share_pct
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    return _save_run(db, user, ds, "retention_budget", payload.model_dump(), res, get_client_ip(request))


@router.post("/resources")
def run_resource_optimization(
    payload: AllocationOptRequest,
    request: Request,
    user: User = Depends(require_permission("optimization:run")),
    db: Session = Depends(get_db),
):
    ds = get_org_dataset(db, payload.dataset_id, user.organization_id)
    df = load_dataset_dataframe(ds, prefer_cleaned=True)
    try:
        res = optimize_business_resources(
            df, total_budget=payload.total_budget, min_share_pct=payload.min_share_pct, max_share_pct=payload.max_share_pct
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    return _save_run(db, user, ds, "resource_allocation", payload.model_dump(), res, get_client_ip(request))


@router.get("/runs")
def list_optimization_runs(
    limit: int = Query(default=30, ge=1, le=100),
    user: User = Depends(require_permission("analytics:read")),
    db: Session = Depends(get_db),
):
    runs = (
        db.query(OptimizationRun)
        .filter(OptimizationRun.organization_id == user.organization_id)
        .order_by(OptimizationRun.created_at.desc())
        .limit(limit)
        .all()
    )
    return {
        "items": [
            {
                "id": r.id,
                "dataset_id": r.dataset_id,
                "optimization_type": r.optimization_type,
                "solver_status": r.solver_status,
                "objective_value": r.objective_value,
                "constraints": r.constraints_json,
                "current_allocation": r.current_allocation_json,
                "recommended_allocation": r.recommended_allocation_json,
                "estimated_impact": r.estimated_impact_json,
                "created_at": r.created_at,
            }
            for r in runs
        ]
    }

