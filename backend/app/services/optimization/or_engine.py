from typing import Any, Dict, List, Optional
import numpy as np
import pandas as pd
from ortools.linear_solver import pywraplp

from app.services.analytics.overview import _compute_profit_series
from app.services.data_engine.profiler import resolve_role_map


def _solve_linear_allocation(
    items: List[Dict[str, Any]],
    total_budget: float,
    min_share_pct: float,
    max_share_pct: float,
    value_key: str,
    label_key: str,
) -> Dict[str, Any]:
    solver = pywraplp.Solver.CreateSolver("GLOP")
    if not solver:
        raise RuntimeError("OR-Tools GLOP linear solver unavailable")

    n = len(items)
    if n == 0:
        raise ValueError("No eligible entities found in dataset for optimization.")

    min_alloc = total_budget * (min_share_pct / 100.0)
    max_alloc = total_budget * (max_share_pct / 100.0)
    if min_alloc * n > total_budget + 1e-6:
        raise ValueError(
            f"Infeasible constraints: minimum {min_share_pct}% across {n} items exceeds 100% of total budget."
        )
    if max_alloc * n < total_budget - 1e-6:
        raise ValueError(
            f"Infeasible constraints: maximum {max_share_pct}% across {n} items cannot allocate 100% of budget."
        )

    x = [solver.NumVar(min_alloc, max_alloc, f"alloc_{i}") for i in range(n)]
    solver.Add(solver.Sum(x) <= total_budget)

    # Objective: maximize expected return = sum(roi_rate_i * x_i)
    objective = solver.Objective()
    for i, item in enumerate(items):
        objective.SetCoefficient(x[i], float(item[value_key]))
    objective.SetMaximization()

    status_code = solver.Solve()
    status_map = {
        pywraplp.Solver.OPTIMAL: "OPTIMAL",
        pywraplp.Solver.FEASIBLE: "FEASIBLE",
        pywraplp.Solver.INFEASIBLE: "INFEASIBLE",
        pywraplp.Solver.UNBOUNDED: "UNBOUNDED",
    }
    status_str = status_map.get(status_code, "UNKNOWN")
    if status_code not in (pywraplp.Solver.OPTIMAL, pywraplp.Solver.FEASIBLE):
        raise ValueError(f"Optimization solver returned status: {status_str}")

    total_hist_base = sum(max(float(it.get("historical_revenue", 1.0)), 1.0) for it in items)
    current_alloc = {}
    recommended_alloc = {}
    comparison = []
    current_obj = 0.0
    rec_obj = 0.0

    for i, item in enumerate(items):
        name = str(item[label_key])
        cur_val = round(total_budget * (max(float(item.get("historical_revenue", 1.0)), 1.0) / total_hist_base), 2)
        rec_val = round(float(x[i].solution_value()), 2)
        roi = float(item[value_key])
        current_alloc[name] = cur_val
        recommended_alloc[name] = rec_val
        current_obj += cur_val * roi
        rec_obj += rec_val * roi
        comparison.append(
            {
                "entity": name,
                "roi_coefficient": round(roi, 4),
                "current_allocation": cur_val,
                "recommended_allocation": rec_val,
                "delta": round(rec_val - cur_val, 2),
                "min_bound": round(min_alloc, 2),
                "max_bound": round(max_alloc, 2),
            }
        )

    total_allocated = round(sum(recommended_alloc.values()), 2)
    return {
        "solver_status": status_str,
        "objective_value": round(rec_obj, 2),
        "baseline_objective_value": round(current_obj, 2),
        "estimated_uplift_value": round(rec_obj - current_obj, 2),
        "estimated_uplift_pct": round(((rec_obj - current_obj) / max(abs(current_obj), 1.0)) * 100.0, 2),
        "total_budget": round(total_budget, 2),
        "total_allocated": total_allocated,
        "constraint_satisfaction": {
            "budget_cap_satisfied": total_allocated <= total_budget + 0.05,
            "bounds_satisfied": all(
                min_alloc - 0.05 <= v <= max_alloc + 0.05 for v in recommended_alloc.values()
            ),
            "min_per_entity": round(min_alloc, 2),
            "max_per_entity": round(max_alloc, 2),
        },
        "current_allocation": current_alloc,
        "recommended_allocation": recommended_alloc,
        "comparison": comparison,
        "disclaimer": (
            "Optimization outputs are model-estimated recommendations derived from historical dataset returns and linear constraints; "
            "they are not guaranteed future financial outcomes."
        ),
    }


def optimize_budget_allocation(
    df: pd.DataFrame,
    total_budget: float = 1_000_000.0,
    min_share_pct: float = 8.0,
    max_share_pct: float = 45.0,
    priority_weights: Optional[Dict[str, float]] = None,
) -> Dict[str, Any]:
    role_map = resolve_role_map(df)
    cat_col = role_map.get("category")
    rev_col = role_map.get("revenue")
    if not cat_col or not rev_col:
        raise ValueError("Budget optimization requires category and revenue columns.")

    work = df.copy()
    work["_rev"] = pd.to_numeric(work[rev_col], errors="coerce").fillna(0.0)
    prof = _compute_profit_series(work, role_map)
    work["_profit"] = prof.fillna(0.0) if prof is not None else work["_rev"] * 0.18

    cdf = work.groupby(cat_col, as_index=False).agg(
        historical_revenue=("_rev", "sum"),
        historical_profit=("_profit", "sum"),
        orders=("_rev", "count"),
    ).sort_values("historical_revenue", ascending=False).head(8)

    weights = priority_weights or {}
    items = []
    for _, r in cdf.iterrows():
        cat = str(r[cat_col])
        rev = max(float(r["historical_revenue"]), 1.0)
        prof_val = float(r["historical_profit"])
        # Expected return multiplier = realized margin * business priority weight
        base_roi = max(0.05, prof_val / rev)
        prio = float(weights.get(cat, 1.0))
        items.append(
            {
                "category": cat,
                "historical_revenue": rev,
                "expected_roi": round(base_roi * prio, 4),
            }
        )

    res = _solve_linear_allocation(
        items, total_budget=total_budget, min_share_pct=min_share_pct, max_share_pct=max_share_pct,
        value_key="expected_roi", label_key="category",
    )
    res["optimization_type"] = "budget_allocation"
    return res


def optimize_product_profitability(
    df: pd.DataFrame,
    total_budget: float = 500_000.0,
    min_share_pct: float = 5.0,
    max_share_pct: float = 35.0,
) -> Dict[str, Any]:
    role_map = resolve_role_map(df)
    prod_col = role_map.get("product_name") or role_map.get("product_id")
    rev_col = role_map.get("revenue")
    if not prod_col or not rev_col:
        raise ValueError("Product profitability optimization requires product and revenue columns.")

    work = df.copy()
    work["_rev"] = pd.to_numeric(work[rev_col], errors="coerce").fillna(0.0)
    prof = _compute_profit_series(work, role_map)
    if prof is None:
        raise ValueError("Product profitability optimization requires profit or unit_cost columns.")
    work["_profit"] = prof.fillna(0.0)

    pdf = work.groupby(prod_col, as_index=False).agg(
        historical_revenue=("_rev", "sum"),
        historical_profit=("_profit", "sum"),
    ).sort_values("historical_profit", ascending=False).head(8)

    items = [
        {
            "product": str(r[prod_col]),
            "historical_revenue": max(float(r["historical_revenue"]), 1.0),
            "profit_ratio": max(0.02, float(r["historical_profit"]) / max(float(r["historical_revenue"]), 1.0)),
        }
        for _, r in pdf.iterrows()
    ]
    res = _solve_linear_allocation(
        items, total_budget=total_budget, min_share_pct=min_share_pct, max_share_pct=max_share_pct,
        value_key="profit_ratio", label_key="product",
    )
    res["optimization_type"] = "product_profitability"
    return res


def optimize_inventory_reorder(
    df: pd.DataFrame,
    reorder_budget: float = 250_000.0,
    max_warehouse_units: int = 2000,
) -> Dict[str, Any]:
    role_map = resolve_role_map(df)
    prod_col = role_map.get("product_name") or role_map.get("product_id")
    stock_col = role_map.get("stock_on_hand")
    reorder_col = role_map.get("reorder_point")
    cost_col = role_map.get("unit_cost")
    rev_col = role_map.get("revenue")
    if not (prod_col and stock_col and reorder_col and cost_col):
        raise ValueError(
            "Inventory reorder optimization requires product, stock_on_hand, reorder_point, and unit_cost columns."
        )

    work = df.copy()
    qty_col = role_map.get("quantity")
    agg = {
        "stock": (stock_col, "last"),
        "reorder": (reorder_col, "last"),
        "unit_cost": (cost_col, "mean"),
        "demand_units": (qty_col, "sum") if qty_col else (rev_col, "count"),
        "avg_rev": (rev_col, "mean") if rev_col else (cost_col, "mean"),
    }
    pdf = work.groupby(prod_col, as_index=False).agg(**agg)
    pdf["deficit"] = (pdf["reorder"] * 1.5 - pdf["stock"]).clip(lower=0.0)
    at_risk = pdf.sort_values("deficit", ascending=False).head(10).reset_index(drop=True)

    solver = pywraplp.Solver.CreateSolver("CBC")
    if not solver:
        solver = pywraplp.Solver.CreateSolver("GLOP")

    x = []
    for i, r in at_risk.iterrows():
        min_u = max(0.0, float(r["reorder"]) - float(r["stock"]))
        max_u = max(min_u + 20.0, float(r["reorder"]) * 2.5)
        x.append(solver.NumVar(0.0, max_u, f"reorder_{i}"))

    solver.Add(solver.Sum(x[i] * float(at_risk.iloc[i]["unit_cost"]) for i in range(len(at_risk))) <= reorder_budget)
    solver.Add(solver.Sum(x) <= float(max_warehouse_units))

    # Maximize shortage coverage value (weighted by deficit urgency & unit margin proxy)
    obj = solver.Objective()
    for i, r in at_risk.iterrows():
        urgency = 1.0 + float(r["deficit"]) / max(float(r["reorder"]), 1.0)
        obj.SetCoefficient(x[i], urgency * float(r["avg_rev"]))
    obj.SetMaximization()

    status_code = solver.Solve()
    status_str = "OPTIMAL" if status_code == pywraplp.Solver.OPTIMAL else ("FEASIBLE" if status_code == pywraplp.Solver.FEASIBLE else "INFEASIBLE")
    if status_code not in (pywraplp.Solver.OPTIMAL, pywraplp.Solver.FEASIBLE):
        raise ValueError(f"Inventory optimization failed with status: {status_str}")

    comparison = []
    rec_alloc = {}
    cur_alloc = {}
    total_cost = 0.0
    total_units = 0.0
    for i, r in at_risk.iterrows():
        pname = str(r[prod_col])
        units = round(float(x[i].solution_value()), 0)
        uc = float(r["unit_cost"])
        total_cost += units * uc
        total_units += units
        cur_alloc[pname] = int(r["stock"])
        rec_alloc[pname] = int(units)
        comparison.append(
            {
                "entity": pname,
                "current_stock": int(r["stock"]),
                "reorder_point": int(r["reorder"]),
                "recommended_reorder_units": int(units),
                "estimated_cost": round(units * uc, 2),
            }
        )

    return {
        "optimization_type": "inventory_reorder",
        "solver_status": status_str,
        "objective_value": round(float(solver.Objective().Value()), 2),
        "total_budget": reorder_budget,
        "total_allocated": round(total_cost, 2),
        "constraint_satisfaction": {
            "budget_cap_satisfied": total_cost <= reorder_budget + 0.5,
            "warehouse_capacity_satisfied": total_units <= max_warehouse_units + 0.5,
            "total_units_ordered": int(total_units),
        },
        "current_allocation": cur_alloc,
        "recommended_allocation": rec_alloc,
        "comparison": comparison,
        "disclaimer": "Recommended reorder quantities are mathematical optimization estimates subject to supplier lead times.",
    }


def optimize_retention_budget(
    df: pd.DataFrame,
    total_budget: float = 300_000.0,
    min_share_pct: float = 10.0,
    max_share_pct: float = 50.0,
) -> Dict[str, Any]:
    role_map = resolve_role_map(df)
    cust_col = role_map.get("customer_id")
    reg_col = role_map.get("region")
    rev_col = role_map.get("revenue")
    churn_col = role_map.get("churn_label")
    if not (cust_col and rev_col):
        raise ValueError("Retention budget optimization requires customer_id and revenue columns.")

    work = df.copy()
    work["_rev"] = pd.to_numeric(work[rev_col], errors="coerce").fillna(0.0)
    group_key = reg_col if reg_col and reg_col in work.columns else role_map.get("category")
    if not group_key:
        raise ValueError("Retention allocation requires region or category segmentation.")

    agg = {"historical_revenue": ("_rev", "sum"), "customers": (cust_col, "nunique")}
    if churn_col and churn_col in work.columns:
        agg["churn_rate"] = (churn_col, "mean")

    gdf = work.groupby(group_key, as_index=False).agg(**agg).sort_values("historical_revenue", ascending=False).head(6)
    items = []
    for _, r in gdf.iterrows():
        churn_r = float(r["churn_rate"]) if "churn_rate" in r else 0.25
        # Retention ROI higher where both customer value and recoverable churn risk exist
        val_per_cust = float(r["historical_revenue"]) / max(float(r["customers"]), 1.0)
        retention_leverage = max(0.1, churn_r * (val_per_cust / 1000.0))
        items.append(
            {
                "segment": str(r[group_key]),
                "historical_revenue": max(float(r["historical_revenue"]), 1.0),
                "retention_leverage": round(retention_leverage, 4),
            }
        )

    res = _solve_linear_allocation(
        items, total_budget=total_budget, min_share_pct=min_share_pct, max_share_pct=max_share_pct,
        value_key="retention_leverage", label_key="segment",
    )
    res["optimization_type"] = "retention_budget"
    return res


def optimize_business_resources(
    df: pd.DataFrame,
    total_budget: float = 800_000.0,
    min_share_pct: float = 10.0,
    max_share_pct: float = 40.0,
) -> Dict[str, Any]:
    role_map = resolve_role_map(df)
    reg_col = role_map.get("region")
    rev_col = role_map.get("revenue")
    if not (reg_col and rev_col):
        raise ValueError("Resource allocation requires region and revenue columns.")

    work = df.copy()
    work["_rev"] = pd.to_numeric(work[rev_col], errors="coerce").fillna(0.0)
    prof = _compute_profit_series(work, role_map)
    work["_profit"] = prof.fillna(0.0) if prof is not None else work["_rev"] * 0.18

    rdf = work.groupby(reg_col, as_index=False).agg(
        historical_revenue=("_rev", "sum"),
        historical_profit=("_profit", "sum"),
    ).sort_values("historical_revenue", ascending=False).head(8)

    items = [
        {
            "region": str(r[reg_col]),
            "historical_revenue": max(float(r["historical_revenue"]), 1.0),
            "efficiency": max(0.05, float(r["historical_profit"]) / max(float(r["historical_revenue"]), 1.0)),
        }
        for _, r in rdf.iterrows()
    ]
    res = _solve_linear_allocation(
        items, total_budget=total_budget, min_share_pct=min_share_pct, max_share_pct=max_share_pct,
        value_key="efficiency", label_key="region",
    )
    res["optimization_type"] = "resource_allocation"
    return res

