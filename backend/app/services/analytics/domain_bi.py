from typing import Any, Dict, Optional
import pandas as pd

from app.services.analytics.filters import apply_analytics_filters
from app.services.analytics.overview import _compute_expense_series, _compute_profit_series, _safe_float


def compute_financial_intelligence(
    df: pd.DataFrame,
    start_date: Optional[str] = None,
    end_date: Optional[str] = None,
    region: Optional[str] = None,
    category: Optional[str] = None,
) -> Dict[str, Any]:
    work, role_map, filter_options = apply_analytics_filters(
        df, start_date=start_date, end_date=end_date, region=region, category=category
    )
    rev_col = role_map.get("revenue")
    if not rev_col or work.empty:
        return {"available": False, "filter_options": filter_options, "reason": "Missing revenue column or empty filter result."}

    work["_rev"] = pd.to_numeric(work[rev_col], errors="coerce").fillna(0.0)
    prof = _compute_profit_series(work, role_map)
    exp = _compute_expense_series(work, role_map)
    if prof is not None:
        work["_profit"] = prof.fillna(0.0)
    if exp is not None:
        work["_expense"] = exp.fillna(0.0)

    total_rev = _safe_float(work["_rev"].sum())
    total_prof = _safe_float(work["_profit"].sum()) if "_profit" in work.columns else None
    total_exp = _safe_float(work["_expense"].sum()) if "_expense" in work.columns else None

    disc_col = role_map.get("discount")
    avg_discount = round(float(pd.to_numeric(work[disc_col], errors="coerce").mean()), 2) if disc_col else None
    neg_margin_orders = int((work["_profit"] < 0).sum()) if "_profit" in work.columns else None

    by_category = []
    cat_col = role_map.get("category")
    if cat_col and cat_col in work.columns:
        agg: Dict[str, Any] = {"revenue": ("_rev", "sum")}
        if "_profit" in work.columns:
            agg["profit"] = ("_profit", "sum")
        if "_expense" in work.columns:
            agg["expenses"] = ("_expense", "sum")
        cdf = work.groupby(cat_col, as_index=False).agg(**agg).sort_values("revenue", ascending=False)
        for _, r in cdf.iterrows():
            rv = _safe_float(r["revenue"])
            pv = _safe_float(r["profit"]) if "profit" in r else None
            by_category.append(
                {
                    "category": str(r[cat_col]),
                    "revenue": rv,
                    "profit": pv,
                    "expenses": _safe_float(r["expenses"]) if "expenses" in r else None,
                    "margin_pct": round((pv / rv) * 100.0, 2) if (pv is not None and rv > 0) else None,
                }
            )

    by_region = []
    reg_col = role_map.get("region")
    if reg_col and reg_col in work.columns:
        agg = {"revenue": ("_rev", "sum")}
        if "_profit" in work.columns:
            agg["profit"] = ("_profit", "sum")
        if "_expense" in work.columns:
            agg["expenses"] = ("_expense", "sum")
        rdf = work.groupby(reg_col, as_index=False).agg(**agg).sort_values("revenue", ascending=False)
        for _, r in rdf.iterrows():
            rv = _safe_float(r["revenue"])
            pv = _safe_float(r["profit"]) if "profit" in r else None
            by_region.append(
                {
                    "region": str(r[reg_col]),
                    "revenue": rv,
                    "profit": pv,
                    "expenses": _safe_float(r["expenses"]) if "expenses" in r else None,
                    "margin_pct": round((pv / rv) * 100.0, 2) if (pv is not None and rv > 0) else None,
                }
            )

    discount_impact = []
    if disc_col and "_profit" in work.columns:
        d = pd.to_numeric(work[disc_col], errors="coerce").fillna(0.0)
        work["_disc_band"] = pd.cut(d, bins=[-0.01, 5, 15, 25, 100], labels=["0–5%", "5–15%", "15–25%", ">25%"])
        ddf = work.groupby("_disc_band", observed=False, as_index=False).agg(
            orders=("_rev", "count"), revenue=("_rev", "sum"), profit=("_profit", "sum")
        )
        for _, r in ddf.iterrows():
            rv = _safe_float(r["revenue"])
            pv = _safe_float(r["profit"])
            discount_impact.append(
                {
                    "discount_band": str(r["_disc_band"]),
                    "orders": int(r["orders"]),
                    "revenue": rv,
                    "profit": pv,
                    "margin_pct": round((pv / rv) * 100.0, 2) if rv > 0 else 0.0,
                }
            )

    return {
        "available": True,
        "filter_options": filter_options,
        "summary": {
            "total_revenue": total_rev,
            "total_profit": total_prof,
            "total_expenses": total_exp,
            "gross_margin_pct": round((total_prof / total_rev) * 100.0, 2) if (total_prof is not None and total_rev > 0) else None,
            "avg_discount_pct": avg_discount,
            "negative_margin_orders": neg_margin_orders,
            "profit_available": total_prof is not None,
        },
        "by_category": by_category,
        "by_region": by_region,
        "discount_impact": discount_impact,
    }


def compute_customer_intelligence(
    df: pd.DataFrame,
    region: Optional[str] = None,
    category: Optional[str] = None,
) -> Dict[str, Any]:
    work, role_map, filter_options = apply_analytics_filters(df, region=region, category=category)
    cust_col = role_map.get("customer_id")
    rev_col = role_map.get("revenue")
    if not cust_col or not rev_col or work.empty:
        return {"available": False, "filter_options": filter_options, "reason": "Requires customer_id and revenue columns."}

    work["_rev"] = pd.to_numeric(work[rev_col], errors="coerce").fillna(0.0)
    prof = _compute_profit_series(work, role_map)
    if prof is not None:
        work["_profit"] = prof.fillna(0.0)

    order_col = role_map.get("order_id")
    agg: Dict[str, Any] = {
        "total_spend": ("_rev", "sum"),
        "orders": (order_col, "nunique") if order_col else ("_rev", "count"),
        "avg_order_value": ("_rev", "mean"),
    }
    if "_profit" in work.columns:
        agg["total_profit"] = ("_profit", "sum")
    if "churn_label" in role_map and role_map["churn_label"] in work.columns:
        agg["churn_label"] = (role_map["churn_label"], "max")
    if "customer_tenure_months" in work.columns:
        agg["tenure_months"] = ("customer_tenure_months", "max")
    if "support_tickets" in work.columns:
        agg["support_tickets"] = ("support_tickets", "max")

    cdf = work.groupby(cust_col, as_index=False).agg(**agg).sort_values("total_spend", ascending=False)
    total_customers = int(len(cdf))
    repeat_customers = int((cdf["orders"] > 1).sum())
    churn_rate = round(float(cdf["churn_label"].mean()) * 100.0, 2) if "churn_label" in cdf.columns else None

    top_customers = []
    for _, r in cdf.head(20).iterrows():
        top_customers.append(
            {
                "customer_id": str(r[cust_col]),
                "total_spend": _safe_float(r["total_spend"]),
                "orders": int(r["orders"]),
                "avg_order_value": _safe_float(r["avg_order_value"]),
                "total_profit": _safe_float(r["total_profit"]) if "total_profit" in r else None,
                "churn_label": int(r["churn_label"]) if "churn_label" in r else None,
                "tenure_months": int(r["tenure_months"]) if "tenure_months" in r else None,
            }
        )

    freq_dist = cdf["orders"].value_counts().sort_index().head(12)
    frequency_distribution = [{"orders": int(k), "customers": int(v)} for k, v in freq_dist.items()]

    return {
        "available": True,
        "filter_options": filter_options,
        "summary": {
            "total_customers": total_customers,
            "repeat_customers": repeat_customers,
            "repeat_rate_pct": round((repeat_customers / max(total_customers, 1)) * 100.0, 2),
            "avg_historical_spend": _safe_float(cdf["total_spend"].mean()),
            "median_historical_spend": _safe_float(cdf["total_spend"].median()),
            "observed_churn_rate_pct": churn_rate,
        },
        "frequency_distribution": frequency_distribution,
        "top_customers": top_customers,
    }


def compute_product_intelligence(
    df: pd.DataFrame,
    region: Optional[str] = None,
    category: Optional[str] = None,
) -> Dict[str, Any]:
    work, role_map, filter_options = apply_analytics_filters(df, region=region, category=category)
    prod_col = role_map.get("product_name") or role_map.get("product_id")
    rev_col = role_map.get("revenue")
    if not prod_col or not rev_col or work.empty:
        return {"available": False, "filter_options": filter_options, "reason": "Requires product_id/product_name and revenue columns."}

    work["_rev"] = pd.to_numeric(work[rev_col], errors="coerce").fillna(0.0)
    prof = _compute_profit_series(work, role_map)
    if prof is not None:
        work["_profit"] = prof.fillna(0.0)

    cat_col = role_map.get("category")
    qty_col = role_map.get("quantity")
    stock_col = role_map.get("stock_on_hand")
    reorder_col = role_map.get("reorder_point")

    agg: Dict[str, Any] = {
        "revenue": ("_rev", "sum"),
        "orders": ("_rev", "count"),
    }
    if cat_col and cat_col in work.columns:
        agg["category"] = (cat_col, "first")
    if qty_col and qty_col in work.columns:
        agg["units_sold"] = (qty_col, "sum")
    if "_profit" in work.columns:
        agg["profit"] = ("_profit", "sum")
    if stock_col and stock_col in work.columns:
        agg["stock_on_hand"] = (stock_col, "last")
    if reorder_col and reorder_col in work.columns:
        agg["reorder_point"] = (reorder_col, "last")

    pdf = work.groupby(prod_col, as_index=False).agg(**agg).sort_values("revenue", ascending=False)
    total_rev = max(float(pdf["revenue"].sum()), 1.0)

    products = []
    at_risk_count = 0
    overstock_count = 0
    for _, r in pdf.head(50).iterrows():
        rv = _safe_float(r["revenue"])
        pv = _safe_float(r["profit"]) if "profit" in r else None
        stock = int(r["stock_on_hand"]) if "stock_on_hand" in r and pd.notna(r["stock_on_hand"]) else None
        reorder = int(r["reorder_point"]) if "reorder_point" in r and pd.notna(r["reorder_point"]) else None
        inv_status = "Unavailable"
        if stock is not None and reorder is not None:
            if stock <= reorder:
                inv_status = "Reorder Risk"
                at_risk_count += 1
            elif stock >= reorder * 2.8:
                inv_status = "Excess Stock"
                overstock_count += 1
            else:
                inv_status = "Healthy"

        products.append(
            {
                "product": str(r[prod_col]),
                "category": str(r["category"]) if "category" in r else "General",
                "revenue": rv,
                "revenue_share_pct": round((rv / total_rev) * 100.0, 2),
                "profit": pv,
                "margin_pct": round((pv / rv) * 100.0, 2) if (pv is not None and rv > 0) else None,
                "orders": int(r["orders"]),
                "units_sold": int(r["units_sold"]) if "units_sold" in r else int(r["orders"]),
                "stock_on_hand": stock,
                "reorder_point": reorder,
                "inventory_status": inv_status,
            }
        )

    return {
        "available": True,
        "filter_options": filter_options,
        "summary": {
            "total_products": int(len(pdf)),
            "inventory_available": stock_col is not None and reorder_col is not None,
            "reorder_risk_skus": at_risk_count if stock_col else None,
            "excess_stock_skus": overstock_count if stock_col else None,
        },
        "products": products,
    }

