from typing import Any, Dict, List, Optional, Tuple
import numpy as np
import pandas as pd


SEMANTIC_PATTERNS: List[Tuple[str, List[str]]] = [
    ("order_id", ["order_id", "invoice_id", "transaction_id"]),
    ("order_date", ["order_date", "order_purchase_timestamp", "purchase_date", "date", "created_at"]),
    ("customer_id", ["customer_unique_id", "customer_id", "client_id", "account_id"]),
    ("product_id", ["product_id", "sku", "item_id"]),
    ("product_name", ["product_name", "item_name", "sku_name"]),
    ("category", ["product_category_english", "product_category_name", "category", "segment"]),
    ("region", ["region", "customer_state", "state", "country", "territory"]),
    ("revenue", ["revenue", "payment_value", "price", "sales", "total_amount", "gmv"]),
    ("unit_price", ["unit_price", "price"]),
    ("unit_cost", ["unit_cost", "cogs", "cost_price"]),
    ("operating_cost", ["operating_cost", "opex", "expense"]),
    ("freight_value", ["freight_value", "shipping_cost"]),
    ("profit", ["profit", "net_profit", "gross_profit", "margin_amount"]),
    ("quantity", ["quantity", "qty", "units", "order_item_id"]),
    ("discount", ["discount_pct", "discount", "discount_rate"]),
    ("stock_on_hand", ["stock_on_hand", "inventory_qty", "stock_level", "inventory"]),
    ("reorder_point", ["reorder_point", "safety_stock", "min_stock"]),
    ("lead_time_days", ["lead_time_days", "lead_time"]),
    ("holding_cost", ["holding_cost", "carrying_cost"]),
    ("churn_label", ["churn_label", "is_churned", "churned", "churn"]),
    ("future_12m_value", ["future_12m_value", "future_clv", "target_clv", "ltv_future"]),
    ("profitability_tier", ["profitability_tier", "profit_tier", "margin_tier"]),
    ("delivery_days", ["delivery_days", "shipping_days"]),
    ("review_score", ["review_score", "rating"]),
]


def infer_semantic_role(col_name: str) -> str:
    lower = col_name.strip().lower()
    for role, patterns in SEMANTIC_PATTERNS:
        if lower in patterns:
            return role
    for role, patterns in SEMANTIC_PATTERNS:
        if any(p in lower for p in patterns):
            return role
    return "feature"


def resolve_role_map(df: pd.DataFrame) -> Dict[str, str]:
    """Map canonical semantic roles to actual dataframe column names."""
    role_map: Dict[str, str] = {}
    cols_lower = {c.lower(): c for c in df.columns}
    for role, patterns in SEMANTIC_PATTERNS:
        for pat in patterns:
            if pat in cols_lower and role not in role_map:
                role_map[role] = cols_lower[pat]
                break
    for col in df.columns:
        role = infer_semantic_role(col)
        if role != "feature" and role not in role_map:
            role_map[role] = col
    return role_map


def _detect_dtype_label(series: pd.Series) -> str:
    if pd.api.types.is_bool_dtype(series):
        return "boolean"
    if pd.api.types.is_integer_dtype(series):
        return "integer"
    if pd.api.types.is_float_dtype(series):
        return "float"
    if pd.api.types.is_datetime64_any_dtype(series):
        return "datetime"
    # Check if string column is parseable as datetime
    sample = series.dropna().astype(str).head(40)
    if len(sample) > 0:
        try:
            parsed = pd.to_datetime(sample, errors="coerce", format="mixed")
            if parsed.notna().mean() > 0.85 and sample.str.contains(r"[-/:T]").mean() > 0.7:
                return "datetime"
        except Exception:
            pass
    return "categorical"


def count_iqr_outliers(series: pd.Series) -> int:
    s = pd.to_numeric(series, errors="coerce").dropna()
    if len(s) < 8 or s.nunique() < 4:
        return 0
    q1 = float(s.quantile(0.25))
    q3 = float(s.quantile(0.75))
    iqr = q3 - q1
    if iqr <= 0:
        return 0
    lower = q1 - 1.5 * iqr
    upper = q3 + 1.5 * iqr
    return int(((s < lower) | (s > upper)).sum())


def detect_invalid_records(df: pd.DataFrame, role_map: Dict[str, str]) -> Tuple[int, List[Dict[str, Any]]]:
    invalid_mask = pd.Series(False, index=df.index)
    checks: List[Dict[str, Any]] = []

    for role in ["revenue", "unit_price", "unit_cost", "quantity", "stock_on_hand"]:
        col = role_map.get(role)
        if col and col in df.columns:
            num = pd.to_numeric(df[col], errors="coerce")
            bad = num.notna() & (num < 0)
            cnt = int(bad.sum())
            if cnt > 0:
                invalid_mask = invalid_mask | bad
                checks.append({"check": f"negative_{role}", "column": col, "count": cnt})

    disc_col = role_map.get("discount")
    if disc_col and disc_col in df.columns:
        num = pd.to_numeric(df[disc_col], errors="coerce")
        bad = num.notna() & ((num < 0) | (num > 100))
        cnt = int(bad.sum())
        if cnt > 0:
            invalid_mask = invalid_mask | bad
            checks.append({"check": "discount_out_of_range_0_100", "column": disc_col, "count": cnt})

    # Detect whitespace/casing inconsistency in categorical columns
    for role in ["category", "region"]:
        col = role_map.get(role)
        if col and col in df.columns:
            vals = df[col].dropna().astype(str)
            dirty = vals != vals.str.strip()
            cnt = int(dirty.sum())
            if cnt > 0:
                checks.append({"check": f"whitespace_inconsistent_{role}", "column": col, "count": cnt})

    return int(invalid_mask.sum()), checks


def evaluate_capabilities(df: pd.DataFrame, role_map: Dict[str, str]) -> Dict[str, Any]:
    has_rev = "revenue" in role_map
    has_cust = "customer_id" in role_map
    has_prod = "product_id" in role_map or "category" in role_map
    has_profit = "profit" in role_map or ("unit_cost" in role_map and has_rev)
    has_inventory = "stock_on_hand" in role_map and "reorder_point" in role_map
    has_churn = "churn_label" in role_map
    has_clv_target = "future_12m_value" in role_map
    has_profit_tier = "profitability_tier" in role_map or has_profit
    numeric_cols = df.select_dtypes(include=[np.number]).columns.tolist()

    return {
        "role_map": role_map,
        "modules": {
            "executive_bi": {
                "supported": has_rev,
                "missing": [] if has_rev else ["revenue / price / payment_value"],
            },
            "financial_profit": {
                "supported": has_profit,
                "missing": [] if has_profit else ["profit or unit_cost + operating_cost"],
                "note": None if has_profit else "Dataset lacks native COGS/cost columns; profit & gross margin are disabled rather than fabricated.",
            },
            "inventory_risk": {
                "supported": has_inventory,
                "missing": [] if has_inventory else ["stock_on_hand", "reorder_point"],
                "note": None if has_inventory else "Dataset lacks inventory stock levels; inventory risk & reorder optimization are disabled.",
            },
            "customer_segmentation": {
                "supported": has_cust and has_rev,
                "missing": [m for m, ok in [("customer_id", has_cust), ("revenue", has_rev)] if not ok],
            },
            "churn_prediction": {
                "supported": has_churn,
                "missing": [] if has_churn else ["churn_label"],
                "note": None if has_churn else "Churn prediction requires an observed churn_label column. NexusOps does not fabricate arbitrary churn labels.",
            },
            "clv_estimation": {
                "supported": has_clv_target or (has_cust and has_rev and "order_date" in role_map),
                "target_mode": "native_future_12m_value" if has_clv_target else "derived_split_window",
                "missing": [],
            },
            "anomaly_detection": {
                "supported": len(numeric_cols) >= 2,
                "missing": [] if len(numeric_cols) >= 2 else ["At least 2 numeric columns"],
            },
            "profitability_classification": {
                "supported": has_profit_tier,
                "missing": [] if has_profit_tier else ["profitability_tier or profit"],
            },
            "deep_learning": {
                "supported": len(numeric_cols) >= 2,
                "missing": [] if len(numeric_cols) >= 2 else ["At least 2 numeric columns"],
            },
            "decision_optimization": {
                "supported": has_rev and ("category" in role_map or has_prod),
                "missing": [] if (has_rev and ("category" in role_map or has_prod)) else ["revenue", "category/product_id"],
            },
        },
    }


def profile_dataframe(df: pd.DataFrame) -> Dict[str, Any]:
    total_rows = int(len(df))
    total_cols = int(len(df.columns))
    role_map = resolve_role_map(df)

    missing_cells = int(df.isna().sum().sum())
    total_cells = max(total_rows * total_cols, 1)
    duplicate_rows = int(df.duplicated().sum())

    total_outliers = 0
    column_profiles: List[Dict[str, Any]] = []

    for col in df.columns:
        s = df[col]
        dtype_label = _detect_dtype_label(s)
        role = infer_semantic_role(col)
        null_cnt = int(s.isna().sum())
        null_pct = round((null_cnt / max(total_rows, 1)) * 100.0, 2)
        uniq_cnt = int(s.nunique(dropna=True))

        stats: Dict[str, Any] = {}
        if dtype_label in ("integer", "float"):
            num = pd.to_numeric(s, errors="coerce").dropna()
            outliers = count_iqr_outliers(s)
            total_outliers += outliers
            if len(num) > 0:
                stats = {
                    "min": round(float(num.min()), 4),
                    "max": round(float(num.max()), 4),
                    "mean": round(float(num.mean()), 4),
                    "median": round(float(num.median()), 4),
                    "std": round(float(num.std(ddof=1)) if len(num) > 1 else 0.0, 4),
                    "outlier_count": outliers,
                }
        else:
            top_vals = s.dropna().astype(str).value_counts().head(5).to_dict()
            stats = {"top_values": {str(k): int(v) for k, v in top_vals.items()}}

        column_profiles.append(
            {
                "column_name": str(col),
                "inferred_dtype": dtype_label,
                "semantic_role": role,
                "null_count": null_cnt,
                "null_pct": null_pct,
                "unique_count": uniq_cnt,
                "stats": stats,
            }
        )

    invalid_records, consistency_checks = detect_invalid_records(df, role_map)

    missing_ratio = missing_cells / total_cells
    dup_ratio = duplicate_rows / max(total_rows, 1)
    invalid_ratio = invalid_records / max(total_rows, 1)
    outlier_ratio = min(total_outliers / max(total_cells, 1), 0.25)

    # Weighted enterprise quality score (0 to 100)
    raw_score = 100.0 - (
        missing_ratio * 180.0
        + dup_ratio * 120.0
        + invalid_ratio * 150.0
        + outlier_ratio * 60.0
    )
    quality_score = round(float(max(0.0, min(100.0, raw_score))), 2)

    capabilities = evaluate_capabilities(df, role_map)

    return {
        "total_records": total_rows,
        "total_columns": total_cols,
        "missing_cells": missing_cells,
        "duplicate_rows": duplicate_rows,
        "outlier_count": total_outliers,
        "invalid_records": invalid_records,
        "quality_score": quality_score,
        "consistency_checks": consistency_checks,
        "columns": column_profiles,
        "capabilities": capabilities,
    }

