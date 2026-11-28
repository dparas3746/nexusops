from typing import Any, Dict, Optional
import pandas as pd

from app.services.data_engine.profiler import resolve_role_map


def apply_analytics_filters(
    df: pd.DataFrame,
    start_date: Optional[str] = None,
    end_date: Optional[str] = None,
    region: Optional[str] = None,
    category: Optional[str] = None,
    product: Optional[str] = None,
    customer: Optional[str] = None,
) -> tuple[pd.DataFrame, Dict[str, str], Dict[str, Any]]:
    role_map = resolve_role_map(df)
    work = df.copy()

    # Extract available filter options BEFORE applying filters so dropdowns stay populated
    options: Dict[str, Any] = {
        "regions": [],
        "categories": [],
        "products": [],
        "customers": [],
        "date_min": None,
        "date_max": None,
    }

    date_col = role_map.get("order_date")
    if date_col and date_col in work.columns:
        work["_parsed_date"] = pd.to_datetime(work[date_col], errors="coerce")
        valid_dates = work["_parsed_date"].dropna()
        if len(valid_dates) > 0:
            options["date_min"] = valid_dates.min().strftime("%Y-%m-%d")
            options["date_max"] = valid_dates.max().strftime("%Y-%m-%d")
        if start_date:
            work = work[work["_parsed_date"] >= pd.to_datetime(start_date)]
        if end_date:
            work = work[work["_parsed_date"] <= pd.to_datetime(end_date)]

    reg_col = role_map.get("region")
    if reg_col and reg_col in df.columns:
        options["regions"] = sorted(df[reg_col].dropna().astype(str).unique().tolist())[:100]
        if region:
            work = work[work[reg_col].astype(str) == region]

    cat_col = role_map.get("category")
    if cat_col and cat_col in df.columns:
        options["categories"] = sorted(df[cat_col].dropna().astype(str).unique().tolist())[:100]
        if category:
            work = work[work[cat_col].astype(str) == category]

    prod_col = role_map.get("product_name") or role_map.get("product_id")
    if prod_col and prod_col in df.columns:
        options["products"] = sorted(df[prod_col].dropna().astype(str).unique().tolist())[:150]
        if product:
            work = work[work[prod_col].astype(str) == product]

    cust_col = role_map.get("customer_id")
    if cust_col and cust_col in df.columns:
        options["customers"] = sorted(df[cust_col].dropna().astype(str).unique().tolist())[:150]
        if customer:
            work = work[work[cust_col].astype(str) == customer]

    return work, role_map, options

