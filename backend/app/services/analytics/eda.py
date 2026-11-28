from typing import Any, Dict, List, Optional
import numpy as np
import pandas as pd

from app.services.analytics.filters import apply_analytics_filters


def compute_eda_report(
    df: pd.DataFrame,
    start_date: Optional[str] = None,
    end_date: Optional[str] = None,
    region: Optional[str] = None,
    category: Optional[str] = None,
) -> Dict[str, Any]:
    work, role_map, filter_options = apply_analytics_filters(
        df, start_date=start_date, end_date=end_date, region=region, category=category
    )
    if "_parsed_date" in work.columns:
        work = work.drop(columns=["_parsed_date"])

    numeric_cols = work.select_dtypes(include=[np.number]).columns.tolist()
    cat_cols = [c for c in work.columns if c not in numeric_cols]

    # 1. Descriptive Statistics
    descriptive_stats: List[Dict[str, Any]] = []
    distributions: Dict[str, List[Dict[str, Any]]] = {}
    outlier_summary: List[Dict[str, Any]] = []

    for col in numeric_cols:
        s = pd.to_numeric(work[col], errors="coerce").dropna()
        if len(s) == 0:
            continue
        q25 = float(s.quantile(0.25))
        q50 = float(s.quantile(0.50))
        q75 = float(s.quantile(0.75))
        iqr = q75 - q25
        lower = q25 - 1.5 * iqr
        upper = q75 + 1.5 * iqr
        outliers = int(((s < lower) | (s > upper)).sum()) if iqr > 0 else 0
        skew_val = float(s.skew()) if len(s) > 2 else 0.0

        descriptive_stats.append(
            {
                "column": col,
                "count": int(len(s)),
                "mean": round(float(s.mean()), 4),
                "median": round(q50, 4),
                "std": round(float(s.std(ddof=1)) if len(s) > 1 else 0.0, 4),
                "min": round(float(s.min()), 4),
                "q25": round(q25, 4),
                "q75": round(q75, 4),
                "max": round(float(s.max()), 4),
                "skewness": round(0.0 if pd.isna(skew_val) else skew_val, 3),
                "outlier_count": outliers,
            }
        )
        outlier_summary.append(
            {
                "column": col,
                "q25": round(q25, 2),
                "median": round(q50, 2),
                "q75": round(q75, 2),
                "iqr_lower": round(lower, 2),
                "iqr_upper": round(upper, 2),
                "outlier_count": outliers,
                "outlier_pct": round((outliers / max(len(s), 1)) * 100.0, 2),
            }
        )

        # Histogram bins (12 bins)
        if s.nunique() > 1:
            counts, edges = np.histogram(s.values, bins=min(12, max(4, int(s.nunique()))))
            bins = []
            for i in range(len(counts)):
                bins.append(
                    {
                        "bin": f"{round(float(edges[i]), 1)}–{round(float(edges[i+1]), 1)}",
                        "count": int(counts[i]),
                    }
                )
            distributions[col] = bins

    # 2. Correlation Matrix (top 14 numeric columns by variance)
    corr_cols = [c for c in numeric_cols if work[c].nunique(dropna=True) > 1][:14]
    corr_matrix: Dict[str, Any] = {"columns": corr_cols, "matrix": []}
    strong_correlations: List[Dict[str, Any]] = []
    if len(corr_cols) >= 2:
        corr_df = work[corr_cols].corr(method="pearson").fillna(0.0)
        for r_col in corr_cols:
            row_vals = [round(float(corr_df.loc[r_col, c_col]), 3) for c_col in corr_cols]
            corr_matrix["matrix"].append({"column": r_col, "values": row_vals})
        for i in range(len(corr_cols)):
            for j in range(i + 1, len(corr_cols)):
                r_val = float(corr_df.iloc[i, j])
                if abs(r_val) >= 0.45:
                    strong_correlations.append(
                        {
                            "feature_a": corr_cols[i],
                            "feature_b": corr_cols[j],
                            "pearson_r": round(r_val, 3),
                            "direction": "positive" if r_val > 0 else "negative",
                        }
                    )
        strong_correlations.sort(key=lambda x: abs(x["pearson_r"]), reverse=True)

    # 3. Categorical Breakdown
    categorical_analysis: List[Dict[str, Any]] = []
    for col in cat_cols[:8]:
        if work[col].nunique(dropna=True) > 200:
            continue
        vc = work[col].dropna().astype(str).value_counts().head(10)
        categorical_analysis.append(
            {
                "column": col,
                "unique_count": int(work[col].nunique(dropna=True)),
                "top_categories": [
                    {
                        "value": str(idx),
                        "count": int(cnt),
                        "pct": round((int(cnt) / max(len(work), 1)) * 100.0, 2),
                    }
                    for idx, cnt in vc.items()
                ],
            }
        )

    # 4. Automated Statistical Findings (strictly derived from real computed statistics)
    findings: List[Dict[str, str]] = []
    for pair in strong_correlations[:3]:
        findings.append(
            {
                "severity": "info",
                "title": f"Strong {pair['direction']} correlation ({pair['pearson_r']})",
                "detail": f"'{pair['feature_a']}' and '{pair['feature_b']}' show Pearson r = {pair['pearson_r']} across {len(work)} records.",
            }
        )
    for st in descriptive_stats:
        if abs(st["skewness"]) >= 1.5:
            findings.append(
                {
                    "severity": "warning",
                    "title": f"High distribution skewness in '{st['column']}'",
                    "detail": f"Skewness is {st['skewness']} (mean={st['mean']}, median={st['median']}); log-scaling or robust scalers may help linear/neural models.",
                }
            )
            break
    for out in sorted(outlier_summary, key=lambda x: x["outlier_pct"], reverse=True)[:2]:
        if out["outlier_pct"] >= 3.0:
            findings.append(
                {
                    "severity": "warning",
                    "title": f"Elevated IQR outlier concentration in '{out['column']}'",
                    "detail": f"{out['outlier_count']} records ({out['outlier_pct']}%) fall outside [{out['iqr_lower']}, {out['iqr_upper']}].",
                }
            )

    rev_col = role_map.get("revenue")
    cat_col = role_map.get("category")
    if rev_col and cat_col and rev_col in work.columns and cat_col in work.columns:
        cat_rev = work.groupby(cat_col)[rev_col].sum().sort_values(ascending=False)
        if len(cat_rev) >= 2 and cat_rev.sum() > 0:
            top2_share = round(float(cat_rev.head(2).sum() / cat_rev.sum()) * 100.0, 1)
            findings.append(
                {
                    "severity": "info",
                    "title": "Category revenue concentration",
                    "detail": f"Top 2 categories ({', '.join(map(str, cat_rev.head(2).index))}) account for {top2_share}% of total revenue.",
                }
            )

    return {
        "records_analyzed": int(len(work)),
        "filter_options": filter_options,
        "descriptive_stats": descriptive_stats,
        "distributions": distributions,
        "correlation_matrix": corr_matrix,
        "strong_correlations": strong_correlations[:10],
        "categorical_analysis": categorical_analysis,
        "outlier_summary": outlier_summary,
        "automated_findings": findings,
    }

