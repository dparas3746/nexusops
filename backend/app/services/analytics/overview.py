from typing import Any, Dict, List, Optional
import numpy as np
import pandas as pd

from app.services.analytics.filters import apply_analytics_filters


def _safe_float(val: Any, default: float = 0.0) -> float:
    try:
        if pd.isna(val) or np.isinf(val):
            return default
        return round(float(val), 2)
    except Exception:
        return default


def _compute_profit_series(df: pd.DataFrame, role_map: Dict[str, str]) -> Optional[pd.Series]:
    if "profit" in role_map and role_map["profit"] in df.columns:
        return pd.to_numeric(df[role_map["profit"]], errors="coerce")
    rev_col = role_map.get("revenue")
    cost_col = role_map.get("unit_cost")
    if rev_col and cost_col and rev_col in df.columns and cost_col in df.columns:
        rev = pd.to_numeric(df[rev_col], errors="coerce").fillna(0.0)
        qty_col = role_map.get("quantity")
        qty = pd.to_numeric(df[qty_col], errors="coerce").fillna(1.0) if qty_col else 1.0
        cogs = pd.to_numeric(df[cost_col], errors="coerce").fillna(0.0) * qty
        op_col = role_map.get("operating_cost")
        opex = pd.to_numeric(df[op_col], errors="coerce").fillna(0.0) if op_col else 0.0
        return rev - cogs - opex
    return None


def _compute_expense_series(df: pd.DataFrame, role_map: Dict[str, str]) -> Optional[pd.Series]:
    cost_col = role_map.get("unit_cost")
    op_col = role_map.get("operating_cost")
    freight_col = role_map.get("freight_value")
    if cost_col and cost_col in df.columns:
        qty_col = role_map.get("quantity")
        qty = pd.to_numeric(df[qty_col], errors="coerce").fillna(1.0) if qty_col else 1.0
        total = pd.to_numeric(df[cost_col], errors="coerce").fillna(0.0) * qty
        if op_col and op_col in df.columns:
            total = total + pd.to_numeric(df[op_col], errors="coerce").fillna(0.0)
        return total
    if op_col and op_col in df.columns:
        return pd.to_numeric(df[op_col], errors="coerce").fillna(0.0)
    if freight_col and freight_col in df.columns:
        return pd.to_numeric(df[freight_col], errors="coerce").fillna(0.0)
    return None


def compute_executive_overview(
    df: pd.DataFrame,
    start_date: Optional[str] = None,
    end_date: Optional[str] = None,
    region: Optional[str] = None,
    category: Optional[str] = None,
    product: Optional[str] = None,
    customer: Optional[str] = None,
) -> Dict[str, Any]:
    work, role_map, filter_options = apply_analytics_filters(
        df, start_date=start_date, end_date=end_date, region=region,
        category=category, product=product, customer=customer,
    )

    rev_col = role_map.get("revenue")
    order_col = role_map.get("order_id")
    cust_col = role_map.get("customer_id")
    cat_col = role_map.get("category")
    reg_col = role_map.get("region")
    prod_col = role_map.get("product_name") or role_map.get("product_id")
    disc_col = role_map.get("discount")

    total_rows = int(len(work))
    if not rev_col or rev_col not in work.columns or total_rows == 0:
        return {
            "empty": total_rows == 0,
            "filter_options": filter_options,
            "kpis": {},
            "charts": {},
            "drilldown": [],
            "notes": ["No matching records or missing revenue column for KPI calculation."],
        }

    work["_rev"] = pd.to_numeric(work[rev_col], errors="coerce").fillna(0.0)
    profit_series = _compute_profit_series(work, role_map)
    expense_series = _compute_expense_series(work, role_map)
    if profit_series is not None:
        work["_profit"] = profit_series.fillna(0.0)
    if expense_series is not None:
        work["_expense"] = expense_series.fillna(0.0)

    total_revenue = _safe_float(work["_rev"].sum())
    total_profit = _safe_float(work["_profit"].sum()) if "_profit" in work.columns else None
    gross_margin_pct = (
        round((total_profit / total_revenue) * 100.0, 2)
        if (total_profit is not None and total_revenue > 0)
        else None
    )

    total_orders = int(work[order_col].nunique()) if order_col and order_col in work.columns else total_rows
    aov = round(total_revenue / max(total_orders, 1), 2)

    active_customers = int(work[cust_col].nunique()) if cust_col and cust_col in work.columns else 0
    if cust_col and cust_col in work.columns and active_customers > 0:
        if "churn_label" in role_map and role_map["churn_label"] in work.columns:
            cust_churn = work.groupby(cust_col)[role_map["churn_label"]].mean()
            retention_rate = round((1.0 - float(cust_churn.mean())) * 100.0, 2)
            retention_basis = "Derived from observed 1 - mean(churn_label)"
        else:
            order_counts = work.groupby(cust_col)[order_col].nunique() if order_col else work.groupby(cust_col).size()
            repeat_pct = float((order_counts > 1).mean()) * 100.0
            retention_rate = round(repeat_pct, 2)
            retention_basis = "Repeat-purchase customer share (>1 order)"
        historical_clv = round(total_revenue / active_customers, 2)
    else:
        retention_rate = None
        retention_basis = "Requires customer_id column"
        historical_clv = None

    # 9. Inventory Risk (honestly guarded)
    stock_col = role_map.get("stock_on_hand")
    reorder_col = role_map.get("reorder_point")
    if stock_col and reorder_col and stock_col in work.columns and reorder_col in work.columns:
        prod_key = prod_col or stock_col
        inv_df = work.groupby(prod_key, as_index=False).agg(
            stock=(stock_col, "last"),
            reorder=(reorder_col, "last"),
        )
        at_risk_skus = int((pd.to_numeric(inv_df["stock"], errors="coerce") <= pd.to_numeric(inv_df["reorder"], errors="coerce")).sum())
        total_skus = max(int(len(inv_df)), 1)
        inventory_risk = {
            "available": True,
            "at_risk_skus": at_risk_skus,
            "total_skus": total_skus,
            "risk_pct": round((at_risk_skus / total_skus) * 100.0, 2),
        }
    else:
        inventory_risk = {
            "available": False,
            "at_risk_skus": None,
            "total_skus": None,
            "risk_pct": None,
            "unavailable_reason": "Requires stock_on_hand and reorder_point columns",
        }

    # 10. Revenue Leakage Indicators
    leakage_amount = 0.0
    leakage_count = 0
    leakage_reasons: List[str] = []
    if disc_col and disc_col in work.columns:
        disc = pd.to_numeric(work[disc_col], errors="coerce").fillna(0.0)
        high_disc = work[disc > 25.0]
        if len(high_disc) > 0:
            leakage_count += int(len(high_disc))
            leakage_amount += float((high_disc["_rev"] * (disc[high_disc.index] / 100.0)).sum())
            leakage_reasons.append(f"{len(high_disc)} high-discount orders (>25%)")
    if "_profit" in work.columns:
        neg_profit = work[work["_profit"] < 0]
        if len(neg_profit) > 0:
            leakage_count += int(len(neg_profit))
            leakage_amount += float(abs(neg_profit["_profit"].sum()))
            leakage_reasons.append(f"{len(neg_profit)} negative-margin orders")
    if "order_status" in work.columns:
        canceled = work[work["order_status"].astype(str).str.lower().isin(["canceled", "unavailable"])]
        if len(canceled) > 0:
            leakage_count += int(len(canceled))
            leakage_amount += float(canceled["_rev"].sum())
            leakage_reasons.append(f"{len(canceled)} canceled/unavailable orders")

    kpis = {
        "total_revenue": total_revenue,
        "total_profit": total_profit,
        "gross_profit_margin_pct": gross_margin_pct,
        "profit_available": total_profit is not None,
        "profit_unavailable_reason": None if total_profit is not None else "Dataset lacks unit_cost / profit columns",
        "total_orders": total_orders,
        "average_order_value": aov,
        "active_customers": active_customers,
        "customer_retention_rate_pct": retention_rate,
        "retention_basis": retention_basis,
        "historical_customer_lifetime_value": historical_clv,
        "inventory_risk": inventory_risk,
        "revenue_leakage": {
            "estimated_leakage_value": round(leakage_amount, 2),
            "flagged_records": leakage_count,
            "leakage_pct_of_revenue": round((leakage_amount / max(total_revenue, 1.0)) * 100.0, 2),
            "drivers": leakage_reasons or ["No major discounting, negative-margin, or canceled order leakage detected"],
        },
    }

    # Charts
    rev_by_category = []
    if cat_col and cat_col in work.columns:
        agg_dict: Dict[str, Any] = {"revenue": ("_rev", "sum"), "orders": ("_rev", "count")}
        if "_profit" in work.columns:
            agg_dict["profit"] = ("_profit", "sum")
        cat_df = work.groupby(cat_col, as_index=False).agg(**agg_dict).sort_values("revenue", ascending=False).head(12)
        for _, r in cat_df.iterrows():
            rev_val = _safe_float(r["revenue"])
            rev_by_category.append(
                {
                    "category": str(r[cat_col]),
                    "revenue": rev_val,
                    "profit": _safe_float(r["profit"]) if "profit" in r else None,
                    "share_pct": round((rev_val / max(total_revenue, 1.0)) * 100.0, 2),
                    "orders": int(r["orders"]),
                }
            )

    perf_by_region = []
    if reg_col and reg_col in work.columns:
        agg_dict = {"revenue": ("_rev", "sum"), "orders": ("_rev", "count")}
        if "_profit" in work.columns:
            agg_dict["profit"] = ("_profit", "sum")
        reg_df = work.groupby(reg_col, as_index=False).agg(**agg_dict).sort_values("revenue", ascending=False).head(15)
        for _, r in reg_df.iterrows():
            rev_val = _safe_float(r["revenue"])
            prof_val = _safe_float(r["profit"]) if "profit" in r else None
            perf_by_region.append(
                {
                    "region": str(r[reg_col]),
                    "revenue": rev_val,
                    "profit": prof_val,
                    "margin_pct": round((prof_val / rev_val) * 100.0, 2) if (prof_val is not None and rev_val > 0) else None,
                    "orders": int(r["orders"]),
                }
            )

    monthly_performance = []
    annual_performance = []
    kpi_comparison = None
    if "_parsed_date" in work.columns and work["_parsed_date"].notna().any():
        dated = work.dropna(subset=["_parsed_date"]).copy()
        dated["_month"] = dated["_parsed_date"].dt.to_period("M").astype(str)
        dated["_year"] = dated["_parsed_date"].dt.year.astype(str)

        agg_dict = {"revenue": ("_rev", "sum"), "orders": ("_rev", "count")}
        if "_profit" in dated.columns:
            agg_dict["profit"] = ("_profit", "sum")
        if "_expense" in dated.columns:
            agg_dict["expenses"] = ("_expense", "sum")

        m_df = dated.groupby("_month", as_index=False).agg(**agg_dict).sort_values("_month")
        for _, r in m_df.iterrows():
            monthly_performance.append(
                {
                    "period": str(r["_month"]),
                    "revenue": _safe_float(r["revenue"]),
                    "profit": _safe_float(r["profit"]) if "profit" in r else None,
                    "expenses": _safe_float(r["expenses"]) if "expenses" in r else None,
                    "orders": int(r["orders"]),
                }
            )

        y_df = dated.groupby("_year", as_index=False).agg(**agg_dict).sort_values("_year")
        for _, r in y_df.iterrows():
            annual_performance.append(
                {
                    "year": str(r["_year"]),
                    "revenue": _safe_float(r["revenue"]),
                    "profit": _safe_float(r["profit"]) if "profit" in r else None,
                    "expenses": _safe_float(r["expenses"]) if "expenses" in r else None,
                    "orders": int(r["orders"]),
                }
            )

        if len(monthly_performance) >= 2:
            curr = monthly_performance[-1]
            prev = monthly_performance[-2]
            rev_delta = round(((curr["revenue"] - prev["revenue"]) / max(prev["revenue"], 1.0)) * 100.0, 2)
            kpi_comparison = {
                "current_period": curr["period"],
                "previous_period": prev["period"],
                "revenue_change_pct": rev_delta,
                "orders_change_pct": round(((curr["orders"] - prev["orders"]) / max(prev["orders"], 1)) * 100.0, 2),
            }

    top_products = []
    bottom_products = []
    if prod_col and prod_col in work.columns:
        agg_dict = {"revenue": ("_rev", "sum"), "orders": ("_rev", "count")}
        if "_profit" in work.columns:
            agg_dict["profit"] = ("_profit", "sum")
        p_df = work.groupby(prod_col, as_index=False).agg(**agg_dict)
        sort_col = "profit" if "_profit" in work.columns else "revenue"
        p_sorted = p_df.sort_values(sort_col, ascending=False)
        for _, r in p_sorted.head(8).iterrows():
            top_products.append(
                {
                    "product": str(r[prod_col]),
                    "revenue": _safe_float(r["revenue"]),
                    "profit": _safe_float(r["profit"]) if "profit" in r else None,
                    "orders": int(r["orders"]),
                }
            )
        for _, r in p_sorted.tail(8).sort_values(sort_col, ascending=True).iterrows():
            bottom_products.append(
                {
                    "product": str(r[prod_col]),
                    "revenue": _safe_float(r["revenue"]),
                    "profit": _safe_float(r["profit"]) if "profit" in r else None,
                    "orders": int(r["orders"]),
                }
            )

    # Customer value tiers (quantile-based summary, separate from K-Means ML segmentation)
    customer_tiers = []
    if cust_col and cust_col in work.columns:
        c_agg = work.groupby(cust_col, as_index=False).agg(spend=("_rev", "sum"), orders=("_rev", "count"))
        if len(c_agg) >= 4:
            q75 = c_agg["spend"].quantile(0.75)
            q40 = c_agg["spend"].quantile(0.40)
            def _tier(v: float) -> str:
                if v >= q75:
                    return "Top Quartile (High Spend)"
                if v >= q40:
                    return "Mid Tier (Core)"
                return "Entry Tier (Low Spend)"
            c_agg["tier"] = c_agg["spend"].apply(_tier)
            t_df = c_agg.groupby("tier", as_index=False).agg(customers=(cust_col, "count"), revenue=("spend", "sum"))
            for _, r in t_df.iterrows():
                customer_tiers.append(
                    {"segment": str(r["tier"]), "customers": int(r["customers"]), "revenue": _safe_float(r["revenue"])}
                )

    # Drill-down top records
    date_col = role_map.get("order_date")
    drill_cols = [c for c in [order_col, date_col, cust_col, reg_col, cat_col, prod_col] if c and c in work.columns]
    drill_df = work.sort_values("_rev", ascending=False).head(25)
    drilldown = []
    for _, r in drill_df.iterrows():
        item = {c: (str(r[c]) if pd.notna(r[c]) else None) for c in drill_cols}
        item["revenue"] = _safe_float(r["_rev"])
        item["profit"] = _safe_float(r["_profit"]) if "_profit" in r else None
        drilldown.append(item)

    return {
        "empty": False,
        "records_matched": total_rows,
        "filter_options": filter_options,
        "kpis": kpis,
        "kpi_comparison": kpi_comparison,
        "charts": {
            "revenue_by_category": rev_by_category,
            "performance_by_region": perf_by_region,
            "monthly_performance": monthly_performance,
            "annual_performance": annual_performance,
            "top_products": top_products,
            "bottom_products": bottom_products,
            "customer_tiers": customer_tiers,
        },
        "drilldown": drilldown,
    }
