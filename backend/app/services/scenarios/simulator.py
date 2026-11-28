from typing import Any, Dict, Optional
import numpy as np
import pandas as pd

from app.services.analytics.overview import _compute_expense_series, _compute_profit_series
from app.services.data_engine.profiler import resolve_role_map
from app.services.dl.trainer import predict_with_dl_artifact
from app.services.ml.predictor import predict_with_ml_artifact


def run_business_scenario(
    df: pd.DataFrame,
    price_change_pct: float = 0.0,
    discount_delta_pct: float = 0.0,
    operating_cost_change_pct: float = 0.0,
    marketing_budget_change_pct: float = 0.0,
    inventory_change_pct: float = 0.0,
    cac_change_pct: float = 0.0,
    model_artifact_path: Optional[str] = None,
    model_prep_path: Optional[str] = None,
    model_framework: Optional[str] = None,
    model_task_type: Optional[str] = None,
) -> Dict[str, Any]:
    role_map = resolve_role_map(df)
    rev_col = role_map.get("revenue")
    if not rev_col or rev_col not in df.columns:
        raise ValueError("Scenario simulation requires a revenue/price column.")

    work = df.copy()
    work["_rev"] = pd.to_numeric(work[rev_col], errors="coerce").fillna(0.0)
    prof_s = _compute_profit_series(work, role_map)
    exp_s = _compute_expense_series(work, role_map)

    base_rev = float(work["_rev"].sum())
    base_exp = float(exp_s.sum()) if exp_s is not None else 0.0
    base_prof = float(prof_s.sum()) if prof_s is not None else (base_rev - base_exp)
    base_margin = round((base_prof / max(base_rev, 1.0)) * 100.0, 2)

    disc_col = role_map.get("discount")
    base_disc = float(pd.to_numeric(work[disc_col], errors="coerce").mean()) if disc_col else 0.0

    # Price elasticity assumption grounded in deterministic demand-price sensitivity:
    # Raising price by +10% yields ~-4.5% volume elasticity unless offset by marketing/inventory
    price_factor = 1.0 + price_change_pct / 100.0
    demand_elasticity = 1.0 - 0.45 * (price_change_pct / 100.0) + 0.18 * (marketing_budget_change_pct / 100.0)
    demand_elasticity = max(0.35, min(1.65, demand_elasticity))

    # Discount changes net realized unit price
    disc_factor = max(0.4, 1.0 - (discount_delta_pct / 100.0))

    sim_df = work.copy()
    sim_df["_sim_rev"] = sim_df["_rev"] * price_factor * disc_factor * demand_elasticity

    # Adjust unit price & discount columns for downstream model re-scoring if present
    if "unit_price" in sim_df.columns:
        sim_df["unit_price"] = pd.to_numeric(sim_df["unit_price"], errors="coerce").fillna(0.0) * price_factor
    if disc_col and disc_col in sim_df.columns:
        sim_df[disc_col] = (pd.to_numeric(sim_df[disc_col], errors="coerce").fillna(0.0) + discount_delta_pct).clip(0.0, 80.0)
    if "operating_cost" in sim_df.columns:
        sim_df["operating_cost"] = pd.to_numeric(sim_df["operating_cost"], errors="coerce").fillna(0.0) * (
            1.0 + operating_cost_change_pct / 100.0
        )
    if "stock_on_hand" in sim_df.columns:
        sim_df["stock_on_hand"] = pd.to_numeric(sim_df["stock_on_hand"], errors="coerce").fillna(0.0) * (
            1.0 + inventory_change_pct / 100.0
        )
    if rev_col in sim_df.columns:
        sim_df[rev_col] = sim_df["_sim_rev"]

    # Operating costs + COGS scaling with volume & explicit opex delta + marketing/CAC delta
    cogs_col = role_map.get("unit_cost")
    qty_col = role_map.get("quantity")
    op_col = role_map.get("operating_cost")

    if cogs_col and cogs_col in work.columns:
        qty = pd.to_numeric(work[qty_col], errors="coerce").fillna(1.0) if qty_col else 1.0
        base_cogs = float((pd.to_numeric(work[cogs_col], errors="coerce").fillna(0.0) * qty).sum())
        sim_cogs = base_cogs * demand_elasticity
        base_opex = float(pd.to_numeric(work[op_col], errors="coerce").fillna(0.0).sum()) if op_col else 0.0
        sim_opex = base_opex * (1.0 + operating_cost_change_pct / 100.0)
    else:
        sim_cogs = base_exp * demand_elasticity
        sim_opex = 0.0

    # Marketing & CAC impact proportional to 4% baseline acquisition spend of revenue
    est_marketing_base = base_rev * 0.04
    marketing_delta_cost = est_marketing_base * ((marketing_budget_change_pct + cac_change_pct) / 100.0)
    inventory_carrying_delta = base_rev * 0.015 * (inventory_change_pct / 100.0)

    sim_rev = float(sim_df["_sim_rev"].sum())
    sim_exp = sim_cogs + sim_opex + marketing_delta_cost + inventory_carrying_delta
    sim_prof = sim_rev - sim_exp
    sim_margin = round((sim_prof / max(sim_rev, 1.0)) * 100.0, 2)

    # Inventory stockout risk recalculation if inventory columns exist
    base_stock_risk = None
    sim_stock_risk = None
    if "stock_on_hand" in work.columns and "reorder_point" in work.columns:
        base_stock_risk = round(float((work["stock_on_hand"] <= work["reorder_point"]).mean()) * 100.0, 2)
        sim_stock_risk = round(float((sim_df["stock_on_hand"] <= sim_df["reorder_point"]).mean()) * 100.0, 2)

    # Optional model-backed prediction comparison
    model_impact = None
    if model_artifact_path and model_prep_path and model_framework:
        sample_n = min(150, len(work))
        base_recs = work.head(sample_n).to_dict(orient="records")
        sim_recs = sim_df.head(sample_n).to_dict(orient="records")
        try:
            if model_framework == "pytorch":
                b_out = predict_with_dl_artifact(model_artifact_path, model_prep_path, base_recs)
                s_out = predict_with_dl_artifact(model_artifact_path, model_prep_path, sim_recs)
            else:
                b_out = predict_with_ml_artifact(model_artifact_path, model_prep_path, base_recs)
                s_out = predict_with_ml_artifact(model_artifact_path, model_prep_path, sim_recs)

            b_vals = [p["probability"] if p["probability"] is not None else p["predicted_value"] for p in b_out["predictions"]]
            s_vals = [p["probability"] if p["probability"] is not None else p["predicted_value"] for p in s_out["predictions"]]
            b_mean = float(np.mean(b_vals))
            s_mean = float(np.mean(s_vals))
            model_impact = {
                "task_type": model_task_type,
                "baseline_mean_prediction": round(b_mean, 4),
                "simulated_mean_prediction": round(s_mean, 4),
                "prediction_delta": round(s_mean - b_mean, 4),
            }
        except Exception:
            model_impact = None

    baseline_kpis = {
        "total_revenue": round(base_rev, 2),
        "total_expenses": round(base_exp, 2),
        "total_profit": round(base_prof, 2),
        "gross_margin_pct": base_margin,
        "avg_discount_pct": round(base_disc, 2),
        "inventory_risk_pct": base_stock_risk,
    }
    simulated_kpis = {
        "total_revenue": round(sim_rev, 2),
        "total_expenses": round(sim_exp, 2),
        "total_profit": round(sim_prof, 2),
        "gross_margin_pct": sim_margin,
        "avg_discount_pct": round(max(0.0, base_disc + discount_delta_pct), 2),
        "inventory_risk_pct": sim_stock_risk,
    }
    delta = {
        "revenue_delta": round(sim_rev - base_rev, 2),
        "revenue_delta_pct": round(((sim_rev - base_rev) / max(abs(base_rev), 1.0)) * 100.0, 2),
        "profit_delta": round(sim_prof - base_prof, 2),
        "profit_delta_pct": round(((sim_prof - base_prof) / max(abs(base_prof), 1.0)) * 100.0, 2),
        "margin_delta_pts": round(sim_margin - base_margin, 2),
        "model_impact": model_impact,
    }

    return {
        "baseline_kpis": baseline_kpis,
        "simulated_kpis": simulated_kpis,
        "delta": delta,
        "disclaimer": (
            "Scenario outputs reflect deterministic financial recalculation (including -0.45 price-demand elasticity) "
            "and trained model re-scoring where selected; treat as decision sensitivity estimates."
        ),
    }

