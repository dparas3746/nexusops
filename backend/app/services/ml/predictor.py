import io
import time
from typing import Any, Dict, List
import joblib
import numpy as np
import pandas as pd

from app.core.storage import storage_backend


def load_joblib_artifact(rel_path: str) -> Any:
    raw = storage_backend.read_bytes(rel_path)
    return joblib.load(io.BytesIO(raw))


def predict_with_ml_artifact(
    model_path: str,
    prep_path: str,
    records: List[Dict[str, Any]],
) -> Dict[str, Any]:
    model = load_joblib_artifact(model_path)
    prep_bundle = load_joblib_artifact(prep_path)

    preprocessor = prep_bundle["preprocessor"]
    feature_cols: List[str] = prep_bundle["feature_columns"]
    label_encoder = prep_bundle.get("label_encoder")
    is_classification: bool = prep_bundle.get("is_classification", False)
    task_type: str = prep_bundle.get("task_type", "prediction")

    input_df = pd.DataFrame(records)
    for col in feature_cols:
        if col not in input_df.columns:
            input_df[col] = np.nan
    X_in = input_df[feature_cols]

    t0 = time.perf_counter()
    X_t = preprocessor.transform(X_in)
    preds = model.predict(X_t)
    probs = model.predict_proba(X_t) if (is_classification and hasattr(model, "predict_proba")) else None
    latency_ms = round(((time.perf_counter() - t0) / max(len(records), 1)) * 1000.0, 4)

    outputs: List[Dict[str, Any]] = []
    for i in range(len(records)):
        if is_classification:
            pred_idx = int(preds[i])
            label = str(label_encoder.inverse_transform([pred_idx])[0]) if label_encoder else str(pred_idx)
            prob_val = float(probs[i, 1]) if (probs is not None and probs.shape[1] == 2) else (
                float(np.max(probs[i])) if probs is not None else None
            )
            risk_tier = None
            if task_type == "churn" and prob_val is not None:
                risk_tier = "High Risk" if prob_val >= 0.65 else ("Moderate Risk" if prob_val >= 0.35 else "Low Risk")
            outputs.append(
                {
                    "row_index": i,
                    "predicted_value": float(pred_idx),
                    "predicted_label": label,
                    "probability": round(prob_val, 4) if prob_val is not None else None,
                    "risk_tier": risk_tier,
                }
            )
        else:
            outputs.append(
                {
                    "row_index": i,
                    "predicted_value": round(float(preds[i]), 2),
                    "predicted_label": None,
                    "probability": None,
                    "risk_tier": None,
                }
            )

    return {
        "inference_latency_ms": latency_ms,
        "feature_columns": feature_cols,
        "predictions": outputs,
    }

