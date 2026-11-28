import io
import time
import uuid
from typing import Any, Dict, List, Optional
import joblib
import numpy as np
import pandas as pd
from catboost import CatBoostClassifier, CatBoostRegressor
from sklearn.cluster import AgglomerativeClustering, KMeans
from sklearn.decomposition import PCA
from sklearn.ensemble import (
    GradientBoostingRegressor,
    IsolationForest,
    RandomForestClassifier,
    RandomForestRegressor,
)
from sklearn.linear_model import LogisticRegression, Ridge
from sklearn.metrics import (
    accuracy_score,
    confusion_matrix,
    davies_bouldin_score,
    f1_score,
    mean_absolute_error,
    mean_squared_error,
    precision_score,
    r2_score,
    recall_score,
    roc_auc_score,
    roc_curve,
    silhouette_score,
)
from sklearn.model_selection import StratifiedKFold, cross_val_score, train_test_split
from sklearn.preprocessing import LabelEncoder, StandardScaler
from xgboost import XGBClassifier, XGBRegressor

from app.core.storage import storage_backend
from app.services.data_engine.profiler import resolve_role_map
from app.services.ml.mlflow_tracker import log_mlflow_run
from app.services.ml.preprocessing import (
    build_preprocessor,
    extract_feature_names,
    select_feature_columns,
)


def _save_joblib(rel_path: str, obj: Any) -> str:
    buf = io.BytesIO()
    joblib.dump(obj, buf)
    storage_backend.save_bytes(rel_path, buf.getvalue(), content_type="application/octet-stream")
    return rel_path


def _extract_feature_importance(model: Any, feature_names: List[str]) -> List[Dict[str, Any]]:
    if hasattr(model, "feature_importances_"):
        importances = np.asarray(model.feature_importances_, dtype=float)
    elif hasattr(model, "coef_"):
        coef = np.asarray(model.coef_, dtype=float)
        importances = np.mean(np.abs(coef), axis=0) if coef.ndim > 1 else np.abs(coef)
    else:
        return []

    total = float(importances.sum()) or 1.0
    pairs = [
        {"feature": str(f), "importance": round(float(val / total), 5)}
        for f, val in zip(feature_names, importances)
    ]
    pairs.sort(key=lambda x: x["importance"], reverse=True)
    return pairs[:20]


def run_customer_segmentation(
    df: pd.DataFrame,
    org_id: str,
    n_clusters: int = 4,
    algorithm: str = "kmeans",
    random_seed: int = 42,
) -> Dict[str, Any]:
    role_map = resolve_role_map(df)
    cust_col = role_map.get("customer_id")
    rev_col = role_map.get("revenue")
    if not cust_col or not rev_col:
        raise ValueError("Customer segmentation requires customer_id and revenue/price columns.")

    work = df.copy()
    work["_rev"] = pd.to_numeric(work[rev_col], errors="coerce").fillna(0.0)
    profit_col = role_map.get("profit")
    if profit_col and profit_col in work.columns:
        work["_profit"] = pd.to_numeric(work[profit_col], errors="coerce").fillna(0.0)
    else:
        work["_profit"] = work["_rev"] * 0.0  # explicitly 0 if unavailable

    order_col = role_map.get("order_id")
    cust_df = work.groupby(cust_col, as_index=False).agg(
        total_spend=("_rev", "sum"),
        order_count=(order_col, "nunique") if order_col else ("_rev", "count"),
        avg_order_value=("_rev", "mean"),
        estimated_profit=("_profit", "sum"),
    )

    if len(cust_df) < max(n_clusters + 2, 10):
        raise ValueError("Not enough unique customers (need at least 10) for clustering.")

    t0 = time.perf_counter()
    feat_cols = ["total_spend", "order_count", "avg_order_value"]
    if profit_col:
        feat_cols.append("estimated_profit")

    scaler = StandardScaler()
    X_scaled = scaler.fit_transform(cust_df[feat_cols].values)

    k = max(2, min(int(n_clusters), min(8, len(cust_df) - 1)))
    if algorithm == "hierarchical":
        clusterer = AgglomerativeClustering(n_clusters=k)
        labels = clusterer.fit_predict(X_scaled)
        inertia = None
    else:
        clusterer = KMeans(n_clusters=k, random_state=random_seed, n_init=10)
        labels = clusterer.fit_predict(X_scaled)
        inertia = round(float(clusterer.inertia_), 2)

    # Also compute hierarchical comparison score when running KMeans
    hier_sil = None
    if algorithm == "kmeans" and len(cust_df) <= 3000:
        h_labels = AgglomerativeClustering(n_clusters=k).fit_predict(X_scaled)
        hier_sil = round(float(silhouette_score(X_scaled, h_labels)), 4)

    sil = round(float(silhouette_score(X_scaled, labels)), 4)
    dbi = round(float(davies_bouldin_score(X_scaled, labels)), 4)

    pca = PCA(n_components=2, random_state=random_seed)
    coords = pca.fit_transform(X_scaled)
    cust_df["cluster_id"] = labels
    cust_df["pca_x"] = np.round(coords[:, 0], 4)
    cust_df["pca_y"] = np.round(coords[:, 1], 4)

    # Assign meaningful segment names strictly by ranking actual cluster centroid spend + frequency
    summary = cust_df.groupby("cluster_id", as_index=False).agg(
        mean_spend=("total_spend", "mean"),
        mean_orders=("order_count", "mean"),
        mean_aov=("avg_order_value", "mean"),
        mean_profit=("estimated_profit", "mean"),
        customer_count=(cust_col, "count"),
    )
    summary["composite_rank"] = (
        summary["mean_spend"].rank(pct=True) * 0.65 + summary["mean_orders"].rank(pct=True) * 0.35
    )
    summary = summary.sort_values("composite_rank", ascending=False).reset_index(drop=True)

    ordered_names = [
        "High-Value Champions",
        "Regular Loyalists",
        "Occasional Buyers",
        "Low-Value / At-Risk",
        "Emerging Accounts",
        "Niche Micro-Spend",
        "Dormant Segment",
        "Minimal Activity",
    ]
    cluster_to_name: Dict[int, str] = {}
    cluster_profiles: List[Dict[str, Any]] = []
    for idx, row in summary.iterrows():
        cid = int(row["cluster_id"])
        name = ordered_names[idx] if idx < len(ordered_names) else f"Segment {idx + 1}"
        cluster_to_name[cid] = name
        cluster_profiles.append(
            {
                "cluster_id": cid,
                "segment_label": name,
                "customer_count": int(row["customer_count"]),
                "mean_spend": round(float(row["mean_spend"]), 2),
                "mean_orders": round(float(row["mean_orders"]), 2),
                "mean_aov": round(float(row["mean_aov"]), 2),
                "mean_profit": round(float(row["mean_profit"]), 2) if profit_col else None,
            }
        )

    cust_df["segment_label"] = cust_df["cluster_id"].map(cluster_to_name)
    duration = round(time.perf_counter() - t0, 3)

    art_id = uuid.uuid4().hex[:10]
    model_path = _save_joblib(f"artifacts/{org_id}/seg_{art_id}_model.joblib", clusterer)
    prep_path = _save_joblib(f"artifacts/{org_id}/seg_{art_id}_scaler.joblib", {"scaler": scaler, "features": feat_cols})

    mlflow_exp_id, mlflow_run_id = log_mlflow_run(
        experiment_name=f"nexusops_{org_id}_segmentation",
        run_name=f"seg_{algorithm}_k{k}",
        params={"algorithm": algorithm, "n_clusters": k, "features": feat_cols, "seed": random_seed},
        metrics={"silhouette_score": sil, "davies_bouldin_index": dbi},
    )

    return {
        "task_type": "segmentation",
        "algorithm": algorithm,
        "framework": "sklearn",
        "artifact_path": model_path,
        "preprocessor_path": prep_path,
        "feature_columns": feat_cols,
        "duration_sec": duration,
        "mlflow_experiment_id": mlflow_exp_id,
        "mlflow_run_id": mlflow_run_id,
        "metrics": [
            {"split": "full", "metric_name": "silhouette_score", "metric_value": sil, "details": {"hierarchical_silhouette": hier_sil, "inertia": inertia}},
            {"split": "full", "metric_name": "davies_bouldin_index", "metric_value": dbi, "details": {}},
        ],
        "cluster_profiles": cluster_profiles,
        "segments_df": cust_df,
        "pca_explained_variance": [round(float(v), 4) for v in pca.explained_variance_ratio_],
    }


def run_supervised_ml(
    df: pd.DataFrame,
    org_id: str,
    task_type: str,  # "churn" | "clv" | "profitability"
    algorithm: str,
    target_column: Optional[str] = None,
    feature_columns: Optional[List[str]] = None,
    hyperparams: Optional[Dict[str, Any]] = None,
    random_seed: int = 42,
) -> Dict[str, Any]:
    role_map = resolve_role_map(df)
    hp = hyperparams or {}

    if task_type == "churn":
        target = target_column or role_map.get("churn_label")
        if not target or target not in df.columns:
            raise ValueError(
                "Churn prediction requires an observed binary 'churn_label' column. "
                "This dataset does not include native churn labels, and NexusOps does not fabricate arbitrary labels."
            )
        # Prevent target leakage from future value or direct churn indicators
        leakage = ["future_12m_value"]
        is_classification = True
    elif task_type == "clv":
        target = target_column or role_map.get("future_12m_value")
        work_df = df.copy()
        if not target or target not in work_df.columns:
            # Defensible split-window future spend derivation on repeat customers if order_date exists
            cust_col = role_map.get("customer_id")
            rev_col = role_map.get("revenue")
            date_col = role_map.get("order_date")
            if not (cust_col and rev_col and date_col):
                raise ValueError(
                    "CLV estimation requires either 'future_12m_value' or customer_id + order_date + revenue columns."
                )
            work_df["_dt"] = pd.to_datetime(work_df[date_col], errors="coerce")
            work_df = work_df.dropna(subset=["_dt"]).sort_values("_dt")
            cutoff = work_df["_dt"].quantile(0.65)
            hist = work_df[work_df["_dt"] <= cutoff]
            fut = work_df[work_df["_dt"] > cutoff]
            hist_agg = hist.groupby(cust_col, as_index=False).agg(
                hist_spend=(rev_col, "sum"),
                hist_orders=(rev_col, "count"),
                hist_aov=(rev_col, "mean"),
            )
            fut_agg = fut.groupby(cust_col, as_index=False).agg(estimated_future_spend=(rev_col, "sum"))
            merged = hist_agg.merge(fut_agg, on=cust_col, how="left").fillna({"estimated_future_spend": 0.0})
            if len(merged) < 30:
                raise ValueError("Insufficient historical customer records for split-window CLV estimation.")
            df = merged
            target = "estimated_future_spend"
        leakage = ["churn_label"]
        is_classification = False
    elif task_type == "profitability":
        target = target_column or role_map.get("profitability_tier")
        if not target or target not in df.columns:
            profit_col = role_map.get("profit")
            rev_col = role_map.get("revenue")
            if profit_col and rev_col and profit_col in df.columns and rev_col in df.columns:
                df = df.copy()
                margin = pd.to_numeric(df[profit_col], errors="coerce") / pd.to_numeric(df[rev_col], errors="coerce").clip(lower=1.0)
                df["derived_profitability_tier"] = np.where(margin >= 0.24, "High", np.where(margin >= 0.08, "Medium", "Low"))
                target = "derived_profitability_tier"
            else:
                raise ValueError("Profitability classification requires 'profitability_tier' or 'profit' + 'revenue' columns.")
        # Exclude direct profit/unit_cost/unit_price when predicting derived tier so it is not trivial identity leakage
        leakage = ["profit", "unit_cost", "future_12m_value"] if target == "derived_profitability_tier" else ["profit"]
        is_classification = True
    else:
        raise ValueError(f"Unsupported supervised ML task_type: {task_type}")

    work = df.dropna(subset=[target]).copy()
    feat_cols = select_feature_columns(work, target_col=target, explicit_features=feature_columns, leakage_cols=leakage)
    if len(feat_cols) < 2:
        raise ValueError("At least 2 non-leakage feature columns are required for training.")

    X = work[feat_cols]
    y_raw = work[target]

    label_encoder = None
    if is_classification:
        label_encoder = LabelEncoder()
        y = label_encoder.fit_transform(y_raw.astype(str))
        n_classes = len(label_encoder.classes_)
        if n_classes < 2:
            raise ValueError("Target column must contain at least 2 distinct classes.")
    else:
        y = pd.to_numeric(y_raw, errors="coerce").fillna(0.0).values
        n_classes = 1

    # 70 / 15 / 15 Stratified (for classification) Train / Validation / Test split BEFORE fitting preprocessor
    strat = y if is_classification else None
    X_train, X_temp, y_train, y_temp = train_test_split(
        X, y, test_size=0.30, random_state=random_seed, stratify=strat
    )
    strat_temp = y_temp if is_classification else None
    X_val, X_test, y_val, y_test = train_test_split(
        X_temp, y_temp, test_size=0.50, random_state=random_seed, stratify=strat_temp
    )

    preprocessor, num_cols, cat_cols = build_preprocessor(X_train)
    X_train_t = preprocessor.fit_transform(X_train)
    X_val_t = preprocessor.transform(X_val)
    X_test_t = preprocessor.transform(X_test)
    transformed_names = extract_feature_names(preprocessor)

    t0 = time.perf_counter()
    n_est = int(hp.get("n_estimators", 120))
    max_depth = int(hp.get("max_depth", 6))
    lr = float(hp.get("learning_rate", 0.08))

    if is_classification:
        if algorithm == "logistic_regression":
            model = LogisticRegression(max_iter=1000, random_state=random_seed, C=float(hp.get("C", 1.0)))
            framework = "sklearn"
        elif algorithm == "random_forest":
            model = RandomForestClassifier(n_estimators=n_est, max_depth=max_depth, random_state=random_seed, n_jobs=-1)
            framework = "sklearn"
        elif algorithm == "xgboost":
            model = XGBClassifier(
                n_estimators=n_est, max_depth=max_depth, learning_rate=lr,
                random_state=random_seed, eval_metric="logloss", n_jobs=2,
            )
            framework = "xgboost"
        elif algorithm == "catboost":
            model = CatBoostClassifier(
                iterations=n_est, depth=min(max_depth, 8), learning_rate=lr,
                random_seed=random_seed, verbose=0,
            )
            framework = "catboost"
        else:
            raise ValueError(f"Unsupported classification algorithm '{algorithm}'")
    else:
        if algorithm == "ridge":
            model = Ridge(alpha=float(hp.get("alpha", 1.0)), random_state=random_seed)
            framework = "sklearn"
        elif algorithm == "random_forest":
            model = RandomForestRegressor(n_estimators=n_est, max_depth=max_depth, random_state=random_seed, n_jobs=-1)
            framework = "sklearn"
        elif algorithm == "xgboost":
            model = XGBRegressor(
                n_estimators=n_est, max_depth=max_depth, learning_rate=lr,
                random_state=random_seed, n_jobs=2,
            )
            framework = "xgboost"
        elif algorithm == "gradient_boosting":
            model = GradientBoostingRegressor(
                n_estimators=n_est, max_depth=min(max_depth, 6), learning_rate=lr, random_state=random_seed
            )
            framework = "sklearn"
        elif algorithm == "catboost":
            model = CatBoostRegressor(
                iterations=n_est, depth=min(max_depth, 8), learning_rate=lr,
                random_seed=random_seed, verbose=0,
            )
            framework = "catboost"
        else:
            raise ValueError(f"Unsupported regression algorithm '{algorithm}'")

    model.fit(X_train_t, y_train)
    train_duration = round(time.perf_counter() - t0, 3)

    t_inf0 = time.perf_counter()
    y_test_pred = model.predict(X_test_t)
    inf_latency_ms = round(((time.perf_counter() - t_inf0) / max(len(X_test_t), 1)) * 1000.0, 4)

    metrics_list: List[Dict[str, Any]] = []
    feat_importance = _extract_feature_importance(model, transformed_names)

    if is_classification:
        avg_mode = "binary" if n_classes == 2 else "weighted"
        for split_name, X_sp, y_sp in [("validation", X_val_t, y_val), ("test", X_test_t, y_test)]:
            preds = model.predict(X_sp)
            acc = round(float(accuracy_score(y_sp, preds)), 4)
            prec = round(float(precision_score(y_sp, preds, average=avg_mode, zero_division=0)), 4)
            rec = round(float(recall_score(y_sp, preds, average=avg_mode, zero_division=0)), 4)
            f1 = round(float(f1_score(y_sp, preds, average=avg_mode, zero_division=0)), 4)

            roc_auc = None
            roc_points = []
            if hasattr(model, "predict_proba"):
                probs = model.predict_proba(X_sp)
                try:
                    if n_classes == 2:
                        roc_auc = round(float(roc_auc_score(y_sp, probs[:, 1])), 4)
                        fpr, tpr, _ = roc_curve(y_sp, probs[:, 1])
                        step = max(1, len(fpr) // 25)
                        roc_points = [{"fpr": round(float(f), 3), "tpr": round(float(t), 3)} for f, t in zip(fpr[::step], tpr[::step])]
                    else:
                        roc_auc = round(float(roc_auc_score(y_sp, probs, multi_class="ovr", average="weighted")), 4)
                except Exception:
                    roc_auc = None

            cm = confusion_matrix(y_sp, preds).tolist()
            details = {
                "confusion_matrix": cm,
                "classes": label_encoder.classes_.tolist(),
                "roc_points": roc_points,
                "feature_importance": feat_importance if split_name == "test" else [],
            }
            metrics_list.extend(
                [
                    {"split": split_name, "metric_name": "accuracy", "metric_value": acc, "details": details},
                    {"split": split_name, "metric_name": "precision", "metric_value": prec, "details": {}},
                    {"split": split_name, "metric_name": "recall", "metric_value": rec, "details": {}},
                    {"split": split_name, "metric_name": "f1_score", "metric_value": f1, "details": {}},
                ]
            )
            if roc_auc is not None:
                metrics_list.append({"split": split_name, "metric_name": "roc_auc", "metric_value": roc_auc, "details": {}})

        # 3-fold CV on training set only (preventing validation/test leakage)
        cv = StratifiedKFold(n_splits=3, shuffle=True, random_state=random_seed)
        cv_scores = cross_val_score(model, X_train_t, y_train, cv=cv, scoring="f1_weighted")
        metrics_list.append(
            {
                "split": "cv",
                "metric_name": "cv_f1_mean",
                "metric_value": round(float(cv_scores.mean()), 4),
                "details": {"cv_std": round(float(cv_scores.std()), 4)},
            }
        )
    else:
        for split_name, X_sp, y_sp in [("validation", X_val_t, y_val), ("test", X_test_t, y_test)]:
            preds = model.predict(X_sp)
            mae = round(float(mean_absolute_error(y_sp, preds)), 3)
            rmse = round(float(np.sqrt(mean_squared_error(y_sp, preds))), 3)
            r2 = round(float(r2_score(y_sp, preds)), 4)
            details = {"feature_importance": feat_importance if split_name == "test" else []}
            metrics_list.extend(
                [
                    {"split": split_name, "metric_name": "mae", "metric_value": mae, "details": details},
                    {"split": split_name, "metric_name": "rmse", "metric_value": rmse, "details": {}},
                    {"split": split_name, "metric_name": "r2", "metric_value": r2, "details": {}},
                ]
            )

    art_id = uuid.uuid4().hex[:10]
    model_path = _save_joblib(f"artifacts/{org_id}/{task_type}_{algorithm}_{art_id}_model.joblib", model)
    prep_bundle = {
        "preprocessor": preprocessor,
        "feature_columns": feat_cols,
        "transformed_names": transformed_names,
        "label_encoder": label_encoder,
        "is_classification": is_classification,
        "task_type": task_type,
        "target_column": target,
        "X_background": X_train_t[: min(100, len(X_train_t))],
    }
    prep_path = _save_joblib(f"artifacts/{org_id}/{task_type}_{algorithm}_{art_id}_prep.joblib", prep_bundle)

    flat_metrics = {f"{m['split']}_{m['metric_name']}": m["metric_value"] for m in metrics_list}
    mlflow_exp_id, mlflow_run_id = log_mlflow_run(
        experiment_name=f"nexusops_{org_id}_{task_type}",
        run_name=f"{task_type}_{algorithm}",
        params={"algorithm": algorithm, "target": target, "n_features": len(feat_cols), "seed": random_seed, **hp},
        metrics={**flat_metrics, "training_duration_sec": train_duration, "inference_latency_ms": inf_latency_ms},
    )

    return {
        "task_type": task_type,
        "algorithm": algorithm,
        "framework": framework,
        "target_column": target,
        "feature_columns": feat_cols,
        "artifact_path": model_path,
        "preprocessor_path": prep_path,
        "duration_sec": train_duration,
        "inference_latency_ms": inf_latency_ms,
        "mlflow_experiment_id": mlflow_exp_id,
        "mlflow_run_id": mlflow_run_id,
        "metrics": metrics_list,
    }


def run_anomaly_detection(
    df: pd.DataFrame,
    org_id: str,
    contamination: float = 0.03,
    random_seed: int = 42,
) -> Dict[str, Any]:
    role_map = resolve_role_map(df)
    num_cols = [
        c for c in df.select_dtypes(include=[np.number]).columns
        if not c.lower().endswith("_id") and c != role_map.get("churn_label") and df[c].nunique(dropna=True) > 3
    ]
    if len(num_cols) < 2:
        raise ValueError("Anomaly detection requires at least 2 continuous numeric columns.")

    work = df.copy()
    X_num = work[num_cols].copy()
    medians = X_num.median()
    X_filled = X_num.fillna(medians)

    t0 = time.perf_counter()
    scaler = StandardScaler()
    X_scaled = scaler.fit_transform(X_filled.values)

    contam = max(0.005, min(0.15, float(contamination)))
    iso = IsolationForest(contamination=contam, random_state=random_seed, n_estimators=150)
    preds = iso.fit_predict(X_scaled)
    # Invert decision_function so higher score = stronger anomaly
    raw_scores = -iso.decision_function(X_scaled)
    threshold = float(np.quantile(raw_scores, 1.0 - contam))

    # Statistical modified Z-score corroboration
    abs_z = np.abs(X_scaled)
    max_z_idx = np.argmax(abs_z, axis=1)

    duration = round(time.perf_counter() - t0, 3)

    ref_col = role_map.get("order_id") or role_map.get("customer_id")
    records: List[Dict[str, Any]] = []
    flagged_indices = np.where(preds == -1)[0]
    # Also include top normal records for score distribution context
    order_idx = np.argsort(-raw_scores)
    keep_idx = list(dict.fromkeys(list(flagged_indices[:120]) + list(order_idx[:40])))

    for idx in keep_idx:
        row_z = abs_z[idx]
        top_feats_idx = np.argsort(-row_z)[:3]
        contribs = [
            {
                "feature": num_cols[fi],
                "value": round(float(X_filled.iloc[idx, fi]), 3),
                "z_score_abs": round(float(row_z[fi]), 2),
                "median": round(float(medians.iloc[fi]), 3),
            }
            for fi in top_feats_idx
        ]
        ref_val = str(work.iloc[idx][ref_col]) if ref_col and ref_col in work.columns else f"ROW-{idx}"
        is_anom = bool(preds[idx] == -1)
        top_c = contribs[0]
        expl = (
            f"Statistical deviation detected primarily in {top_c['feature']} "
            f"(value={top_c['value']}, median={top_c['median']}, |z|={top_c['z_score_abs']}). "
            "Requires analyst review; statistical anomalies are not automatically classified as fraud."
        )
        records.append(
            {
                "record_ref": ref_val,
                "detector": "isolation_forest",
                "anomaly_score": round(float(raw_scores[idx]), 4),
                "threshold": round(threshold, 4),
                "is_anomaly": is_anom,
                "contributing_features": contribs,
                "explanation_text": expl,
            }
        )

    art_id = uuid.uuid4().hex[:10]
    model_path = _save_joblib(f"artifacts/{org_id}/anom_isoforest_{art_id}.joblib", iso)
    prep_path = _save_joblib(
        f"artifacts/{org_id}/anom_isoforest_{art_id}_prep.joblib",
        {"scaler": scaler, "features": num_cols, "medians": medians.to_dict()},
    )

    anom_count = int((preds == -1).sum())
    anom_rate = round((anom_count / max(len(work), 1)) * 100.0, 2)

    mlflow_exp_id, mlflow_run_id = log_mlflow_run(
        experiment_name=f"nexusops_{org_id}_anomaly",
        run_name="isolation_forest",
        params={"contamination": contam, "features": num_cols, "seed": random_seed},
        metrics={"flagged_anomalies": float(anom_count), "anomaly_rate_pct": anom_rate},
    )

    return {
        "task_type": "anomaly",
        "algorithm": "isolation_forest",
        "framework": "sklearn",
        "feature_columns": num_cols,
        "artifact_path": model_path,
        "preprocessor_path": prep_path,
        "duration_sec": duration,
        "mlflow_experiment_id": mlflow_exp_id,
        "mlflow_run_id": mlflow_run_id,
        "metrics": [
            {"split": "full", "metric_name": "flagged_anomalies", "metric_value": float(anom_count), "details": {"total_records": len(work), "threshold": round(threshold, 4)}},
            {"split": "full", "metric_name": "anomaly_rate_pct", "metric_value": anom_rate, "details": {}},
        ],
        "anomaly_records": records,
    }

