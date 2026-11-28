from typing import Any, Dict, List, Tuple
import numpy as np
import pandas as pd

from app.services.data_engine.profiler import profile_dataframe, resolve_role_map


def clean_dataframe(
    df: pd.DataFrame,
    remove_duplicates: bool = True,
    handle_missing: str = "impute",  # "impute" | "drop" | "none"
    standardize_categories: bool = True,
    handle_outliers: str = "clip",  # "clip" | "drop" | "none"
    handle_invalid: str = "fix_or_drop",  # "fix_or_drop" | "none"
) -> Tuple[pd.DataFrame, List[Dict[str, Any]], Dict[str, Any]]:
    """
    Execute an auditable, non-destructive cleaning pipeline on a copy of the DataFrame.
    Returns (cleaned_df, operations_log, after_profile).
    """
    cleaned = df.copy()
    operations: List[Dict[str, Any]] = []
    role_map = resolve_role_map(cleaned)

    # 1. Category & string standardization (strip whitespace + consistent Title Case for categories/regions)
    if standardize_categories:
        standardized_cols = []
        for role in ["category", "region", "product_name"]:
            col = role_map.get(role)
            if col and col in cleaned.columns and cleaned[col].dtype == object:
                before_vals = cleaned[col].dropna().astype(str)
                cleaned[col] = cleaned[col].apply(
                    lambda v: " ".join(str(v).strip().split()).title()
                    if pd.notna(v) and "_" not in str(v)
                    else (str(v).strip().lower() if pd.notna(v) else v)
                )
                after_vals = cleaned[col].dropna().astype(str)
                changed = int((before_vals != after_vals).sum())
                if changed > 0:
                    standardized_cols.append({"column": col, "rows_standardized": changed})
        if standardized_cols:
            operations.append(
                {
                    "step": "standardize_categories",
                    "description": "Trimmed whitespace and normalized casing on categorical attributes",
                    "details": standardized_cols,
                }
            )

    # 2. Data type correction (numeric & datetime coercion)
    coerced_cols = []
    for col in cleaned.columns:
        if cleaned[col].dtype == object:
            sample = cleaned[col].dropna().astype(str)
            if len(sample) > 0:
                num_test = pd.to_numeric(sample, errors="coerce")
                if num_test.notna().mean() > 0.92:
                    cleaned[col] = pd.to_numeric(cleaned[col], errors="coerce")
                    coerced_cols.append({"column": col, "target_type": "numeric"})
    if coerced_cols:
        operations.append(
            {
                "step": "type_correction",
                "description": "Coerced numeric-formatted string columns to numeric dtypes",
                "details": coerced_cols,
            }
        )

    # 3. Duplicate removal
    if remove_duplicates:
        before_rows = len(cleaned)
        cleaned = cleaned.drop_duplicates().reset_index(drop=True)
        removed = before_rows - len(cleaned)
        operations.append(
            {
                "step": "remove_duplicates",
                "description": f"Removed {removed} exact duplicate rows",
                "rows_removed": removed,
            }
        )

    # 4. Invalid record handling
    if handle_invalid == "fix_or_drop":
        invalid_fixed = 0
        rows_dropped = 0
        disc_col = role_map.get("discount")
        if disc_col and disc_col in cleaned.columns:
            num = pd.to_numeric(cleaned[disc_col], errors="coerce")
            out_range = num.notna() & ((num < 0) | (num > 100))
            if out_range.any():
                cleaned[disc_col] = num.clip(lower=0.0, upper=100.0)
                invalid_fixed += int(out_range.sum())

        for role in ["revenue", "unit_price", "unit_cost", "quantity", "stock_on_hand"]:
            col = role_map.get(role)
            if col and col in cleaned.columns:
                num = pd.to_numeric(cleaned[col], errors="coerce")
                bad = num.notna() & (num < 0)
                if bad.any():
                    rows_dropped += int(bad.sum())
                    cleaned = cleaned[~bad].reset_index(drop=True)

        operations.append(
            {
                "step": "handle_invalid_records",
                "description": f"Clipped {invalid_fixed} out-of-range discounts and removed {rows_dropped} negative-amount records",
                "invalid_fixed": invalid_fixed,
                "rows_removed": rows_dropped,
            }
        )

    # 5. Missing value handling
    if handle_missing == "drop":
        before_rows = len(cleaned)
        cleaned = cleaned.dropna().reset_index(drop=True)
        operations.append(
            {
                "step": "missing_values_drop",
                "description": f"Dropped {before_rows - len(cleaned)} rows with missing values",
                "rows_removed": before_rows - len(cleaned),
            }
        )
    elif handle_missing == "impute":
        imputed_details = []
        for col in cleaned.columns:
            nulls = int(cleaned[col].isna().sum())
            if nulls == 0:
                continue
            if pd.api.types.is_numeric_dtype(cleaned[col]):
                fill_val = float(cleaned[col].median()) if cleaned[col].notna().any() else 0.0
                cleaned[col] = cleaned[col].fillna(fill_val)
                imputed_details.append({"column": col, "strategy": "median", "filled": nulls, "value": round(fill_val, 4)})
            else:
                mode_series = cleaned[col].dropna().mode()
                fill_val = str(mode_series.iloc[0]) if len(mode_series) > 0 else "Unknown"
                cleaned[col] = cleaned[col].fillna(fill_val)
                imputed_details.append({"column": col, "strategy": "mode", "filled": nulls, "value": fill_val})
        operations.append(
            {
                "step": "missing_values_impute",
                "description": f"Imputed missing cells across {len(imputed_details)} columns (median for numeric, mode for categorical)",
                "details": imputed_details,
            }
        )

    # 6. Outlier handling on numeric business metrics (excluding binary/ID/label columns)
    if handle_outliers in ("clip", "drop"):
        skip_roles = {"churn_label", "order_id", "customer_id", "product_id", "quantity"}
        outlier_details = []
        for col in cleaned.select_dtypes(include=[np.number]).columns:
            role = next((r for r, c in role_map.items() if c == col), "feature")
            if role in skip_roles or cleaned[col].nunique() < 8:
                continue
            q1 = float(cleaned[col].quantile(0.25))
            q3 = float(cleaned[col].quantile(0.75))
            iqr = q3 - q1
            if iqr <= 0:
                continue
            lower = q1 - 1.5 * iqr
            upper = q3 + 1.5 * iqr
            mask = (cleaned[col] < lower) | (cleaned[col] > upper)
            cnt = int(mask.sum())
            if cnt > 0:
                if handle_outliers == "clip":
                    cleaned[col] = cleaned[col].clip(lower=lower, upper=upper)
                else:
                    cleaned = cleaned[~mask].reset_index(drop=True)
                outlier_details.append({"column": col, "affected_rows": cnt, "action": handle_outliers})
        if outlier_details:
            operations.append(
                {
                    "step": f"outliers_{handle_outliers}",
                    "description": f"Applied IQR {handle_outliers} across {len(outlier_details)} numeric columns",
                    "details": outlier_details,
                }
            )

    after_profile = profile_dataframe(cleaned)
    return cleaned, operations, after_profile

