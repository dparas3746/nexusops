import io
from typing import Any, Dict, List
import joblib
import numpy as np
import pandas as pd
import shap
import torch

from app.core.storage import storage_backend
from app.services.dl.mlp import TabularMLP
from app.services.dl.tabnet import TabularTabNet


def _load_bundle(artifact_path: str, prep_path: str, framework: str):
    prep_bundle = joblib.load(io.BytesIO(storage_backend.read_bytes(prep_path)))
    if framework == "pytorch":
        ckpt = torch.load(io.BytesIO(storage_backend.read_bytes(artifact_path)), map_location="cpu", weights_only=False)
        arch = ckpt["architecture"]
        kwargs = ckpt["model_kwargs"]
        if arch == "mlp":
            model = TabularMLP(**kwargs)
        elif arch == "tabnet":
            model = TabularTabNet(**kwargs)
        else:
            raise ValueError("SHAP local explanations apply to supervised MLP and TabNet models.")
        model.load_state_dict(ckpt["state_dict"])
        model.eval()
        return model, ckpt, prep_bundle
    model = joblib.load(io.BytesIO(storage_backend.read_bytes(artifact_path)))
    return model, None, prep_bundle


def _predict_fn_for_kernel(model, ckpt: Dict[str, Any], X_np: np.ndarray) -> np.ndarray:
    with torch.no_grad():
        logits = model(torch.tensor(X_np.astype(np.float32)))
        if ckpt["is_classification"]:
            if ckpt["n_classes"] == 2:
                return torch.sigmoid(logits.squeeze(-1)).numpy()
            return torch.softmax(logits, dim=-1)[:, 0].numpy()
        y_mean = float(ckpt.get("y_mean", 0.0))
        y_std = float(ckpt.get("y_std", 1.0))
        return logits.squeeze(-1).numpy() * y_std + y_mean


def _compute_shap_array(
    model: Any,
    ckpt: Dict[str, Any] | None,
    prep_bundle: Dict[str, Any],
    framework: str,
    X_eval: np.ndarray,
) -> tuple[np.ndarray, float]:
    X_bg = prep_bundle.get("X_background")
    if X_bg is None or len(X_bg) == 0:
        X_bg = X_eval[: min(50, len(X_eval))]
    X_bg_sample = X_bg[: min(40, len(X_bg))]

    if framework == "pytorch":
        explainer = shap.KernelExplainer(lambda arr: _predict_fn_for_kernel(model, ckpt, arr), X_bg_sample)
        sv = explainer.shap_values(X_eval, nsamples=60, silent=True)
        base = float(np.asarray(explainer.expected_value).reshape(-1)[0])
        arr = np.asarray(sv)
        if arr.ndim == 3:
            arr = arr[:, :, 0]
        return arr, base

    # Tree or Linear models
    model_name = type(model).__name__.lower()
    if any(k in model_name for k in ("forest", "xgb", "catboost", "gradientboosting")):
        try:
            explainer = shap.TreeExplainer(model)
            sv = explainer.shap_values(X_eval)
            ev = explainer.expected_value
        except Exception:
            fn = model.predict_proba if hasattr(model, "predict_proba") else model.predict
            explainer = shap.KernelExplainer(fn, X_bg_sample)
            sv = explainer.shap_values(X_eval, nsamples=60, silent=True)
            ev = explainer.expected_value
    elif "logistic" in model_name or "ridge" in model_name:
        explainer = shap.LinearExplainer(model, X_bg_sample)
        sv = explainer.shap_values(X_eval)
        ev = explainer.expected_value
    else:
        fn = model.predict_proba if hasattr(model, "predict_proba") else model.predict
        explainer = shap.KernelExplainer(fn, X_bg_sample)
        sv = explainer.shap_values(X_eval, nsamples=60, silent=True)
        ev = explainer.expected_value

    if isinstance(sv, list):
        idx = 1 if len(sv) == 2 else 0
        arr = np.asarray(sv[idx])
        base = float(np.asarray(ev).reshape(-1)[idx]) if np.asarray(ev).size > 1 else float(np.asarray(ev).reshape(-1)[0])
    else:
        arr = np.asarray(sv)
        if arr.ndim == 3:
            idx = 1 if arr.shape[2] == 2 else 0
            arr = arr[:, :, idx]
            ev_arr = np.asarray(ev).reshape(-1)
            base = float(ev_arr[idx]) if len(ev_arr) > idx else float(ev_arr[0])
        else:
            base = float(np.asarray(ev).reshape(-1)[0])
    return arr, base


def compute_global_shap(
    artifact_path: str,
    prep_path: str,
    framework: str,
    df: pd.DataFrame,
    sample_size: int = 80,
) -> Dict[str, Any]:
    model, ckpt, prep_bundle = _load_bundle(artifact_path, prep_path, framework)
    feat_cols: List[str] = prep_bundle["feature_columns"]
    transformed_names: List[str] = prep_bundle["transformed_names"]
    preprocessor = prep_bundle["preprocessor"]

    sample_df = df.head(min(sample_size, len(df))).copy()
    for col in feat_cols:
        if col not in sample_df.columns:
            sample_df[col] = np.nan

    X_t = preprocessor.transform(sample_df[feat_cols])
    shap_arr, base_val = _compute_shap_array(model, ckpt, prep_bundle, framework, X_t)

    mean_abs = np.mean(np.abs(shap_arr), axis=0)
    mean_signed = np.mean(shap_arr, axis=0)
    total = float(mean_abs.sum()) or 1.0

    global_importance = []
    for i, fname in enumerate(transformed_names):
        global_importance.append(
            {
                "feature": fname,
                "mean_abs_shap": round(float(mean_abs[i]), 5),
                "normalized_importance": round(float(mean_abs[i] / total), 4),
                "mean_direction": round(float(mean_signed[i]), 5),
                "effect_direction": "positive" if mean_signed[i] >= 0 else "negative",
            }
        )
    global_importance.sort(key=lambda x: x["mean_abs_shap"], reverse=True)

    # Summary / beeswarm-like sample points for top 8 features
    top_indices = [transformed_names.index(g["feature"]) for g in global_importance[:8]]
    summary_points = []
    for r_i in range(min(30, len(X_t))):
        for f_idx in top_indices:
            summary_points.append(
                {
                    "feature": transformed_names[f_idx],
                    "shap_value": round(float(shap_arr[r_i, f_idx]), 5),
                    "scaled_feature_value": round(float(X_t[r_i, f_idx]), 3),
                }
            )

    return {
        "sample_size": int(len(X_t)),
        "base_value": round(base_val, 5),
        "global_importance": global_importance[:20],
        "summary_points": summary_points,
        "disclaimer": (
            "SHAP values quantify how each input variable contributed to the trained model's prediction relative to the baseline expectation. "
            "Feature attribution reflects statistical model behavior and does not establish causal business effects."
        ),
    }


def compute_local_shap(
    artifact_path: str,
    prep_path: str,
    framework: str,
    record: Dict[str, Any],
) -> Dict[str, Any]:
    model, ckpt, prep_bundle = _load_bundle(artifact_path, prep_path, framework)
    feat_cols: List[str] = prep_bundle["feature_columns"]
    transformed_names: List[str] = prep_bundle["transformed_names"]
    preprocessor = prep_bundle["preprocessor"]

    rec_df = pd.DataFrame([record])
    for col in feat_cols:
        if col not in rec_df.columns:
            rec_df[col] = np.nan

    X_t = preprocessor.transform(rec_df[feat_cols])
    shap_arr, base_val = _compute_shap_array(model, ckpt, prep_bundle, framework, X_t)
    row_sv = shap_arr[0]

    if framework == "pytorch":
        pred_val = float(_predict_fn_for_kernel(model, ckpt, X_t)[0])
    elif hasattr(model, "predict_proba"):
        probs = model.predict_proba(X_t)[0]
        pred_val = float(probs[1] if len(probs) == 2 else np.max(probs))
    else:
        pred_val = float(model.predict(X_t)[0])

    contributions = []
    for i, fname in enumerate(transformed_names):
        sv = float(row_sv[i])
        contributions.append(
            {
                "feature": fname,
                "shap_value": round(sv, 5),
                "abs_shap": round(abs(sv), 5),
                "direction": "increases_prediction" if sv >= 0 else "decreases_prediction",
                "scaled_value": round(float(X_t[0, i]), 3),
            }
        )
    contributions.sort(key=lambda x: x["abs_shap"], reverse=True)

    top_pos = [c for c in contributions if c["shap_value"] > 0][:3]
    top_neg = [c for c in contributions if c["shap_value"] < 0][:3]

    return {
        "base_value": round(base_val, 5),
        "predicted_value": round(pred_val, 5),
        "contributions": contributions[:18],
        "reasoning_summary": {
            "top_positive_drivers": [f"{c['feature']} (+{c['shap_value']})" for c in top_pos],
            "top_negative_drivers": [f"{c['feature']} ({c['shap_value']})" for c in top_neg],
        },
        "disclaimer": (
            "Local SHAP attribution explains which inputs pushed this specific model output up or down relative to the training baseline; "
            "it is not a causal proof."
        ),
    }

