import io
import random
import time
import uuid
from typing import Any, Dict, List, Optional
import joblib
import numpy as np
import pandas as pd
import torch
import torch.nn as nn
from sklearn.metrics import (
    accuracy_score,
    confusion_matrix,
    f1_score,
    mean_absolute_error,
    mean_squared_error,
    precision_score,
    r2_score,
    recall_score,
    roc_auc_score,
)
from sklearn.model_selection import train_test_split
from sklearn.preprocessing import LabelEncoder, StandardScaler
from torch.utils.data import DataLoader, TensorDataset

from app.core.storage import storage_backend
from app.services.data_engine.profiler import resolve_role_map
from app.services.dl.autoencoder import DenoisingAutoencoder
from app.services.dl.mlp import TabularMLP
from app.services.dl.tabnet import TabularTabNet
from app.services.ml.mlflow_tracker import log_mlflow_run
from app.services.ml.preprocessing import (
    build_preprocessor,
    extract_feature_names,
    select_feature_columns,
)


def _set_seed(seed: int) -> None:
    random.seed(seed)
    np.random.seed(seed)
    torch.manual_seed(seed)


def _get_optimizer(name: str, params, lr: float):
    opt = name.lower()
    if opt == "adamw":
        return torch.optim.AdamW(params, lr=lr, weight_decay=1e-4)
    if opt == "sgd":
        return torch.optim.SGD(params, lr=lr, momentum=0.9)
    return torch.optim.Adam(params, lr=lr)


def _save_torch_checkpoint(rel_path: str, state: Dict[str, Any]) -> str:
    buf = io.BytesIO()
    torch.save(state, buf)
    storage_backend.save_bytes(rel_path, buf.getvalue(), content_type="application/octet-stream")
    return rel_path


def _save_joblib(rel_path: str, obj: Any) -> str:
    buf = io.BytesIO()
    joblib.dump(obj, buf)
    storage_backend.save_bytes(rel_path, buf.getvalue(), content_type="application/octet-stream")
    return rel_path


def train_supervised_dl(
    df: pd.DataFrame,
    org_id: str,
    architecture: str,  # "mlp" | "tabnet"
    task_type: str,  # "churn" | "clv" | "profitability"
    target_column: Optional[str] = None,
    feature_columns: Optional[List[str]] = None,
    hyperparams: Optional[Dict[str, Any]] = None,
    random_seed: int = 42,
) -> Dict[str, Any]:
    _set_seed(random_seed)
    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    role_map = resolve_role_map(df)
    hp = hyperparams or {}

    if task_type == "churn":
        target = target_column or role_map.get("churn_label")
        if not target or target not in df.columns:
            raise ValueError(
                "Churn prediction requires an observed 'churn_label' column. "
                "NexusOps does not fabricate arbitrary churn labels."
            )
        leakage = ["future_12m_value"]
        is_classification = True
    elif task_type == "clv":
        target = target_column or role_map.get("future_12m_value")
        if not target or target not in df.columns:
            cust_col = role_map.get("customer_id")
            rev_col = role_map.get("revenue")
            date_col = role_map.get("order_date")
            if not (cust_col and rev_col and date_col):
                raise ValueError("CLV estimation requires 'future_12m_value' or customer_id + order_date + revenue.")
            w = df.copy()
            w["_dt"] = pd.to_datetime(w[date_col], errors="coerce")
            w = w.dropna(subset=["_dt"]).sort_values("_dt")
            cutoff = w["_dt"].quantile(0.65)
            hist = w[w["_dt"] <= cutoff].groupby(cust_col, as_index=False).agg(
                hist_spend=(rev_col, "sum"), hist_orders=(rev_col, "count"), hist_aov=(rev_col, "mean")
            )
            fut = w[w["_dt"] > cutoff].groupby(cust_col, as_index=False).agg(estimated_future_spend=(rev_col, "sum"))
            df = hist.merge(fut, on=cust_col, how="left").fillna({"estimated_future_spend": 0.0})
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
                raise ValueError("Profitability classification requires 'profitability_tier' or 'profit' + 'revenue'.")
        leakage = ["profit", "unit_cost", "future_12m_value"] if target == "derived_profitability_tier" else ["profit"]
        is_classification = True
    else:
        raise ValueError(f"Unsupported DL supervised task: {task_type}")

    work = df.dropna(subset=[target]).copy()
    feat_cols = select_feature_columns(work, target_col=target, explicit_features=feature_columns, leakage_cols=leakage)
    if len(feat_cols) < 2:
        raise ValueError("At least 2 non-leakage features are required.")

    X = work[feat_cols]
    y_raw = work[target]
    label_encoder = None
    if is_classification:
        label_encoder = LabelEncoder()
        y = label_encoder.fit_transform(y_raw.astype(str))
        n_classes = len(label_encoder.classes_)
        if n_classes < 2:
            raise ValueError("Target must contain at least 2 classes.")
        output_dim = 1 if n_classes == 2 else n_classes
    else:
        y = pd.to_numeric(y_raw, errors="coerce").fillna(0.0).values.astype(np.float32)
        n_classes = 1
        output_dim = 1

    strat = y if is_classification else None
    X_train, X_temp, y_train, y_temp = train_test_split(X, y, test_size=0.30, random_state=random_seed, stratify=strat)
    strat_temp = y_temp if is_classification else None
    X_val, X_test, y_val, y_test = train_test_split(X_temp, y_temp, test_size=0.50, random_state=random_seed, stratify=strat_temp)

    preprocessor, _, _ = build_preprocessor(X_train)
    X_train_t = preprocessor.fit_transform(X_train).astype(np.float32)
    X_val_t = preprocessor.transform(X_val).astype(np.float32)
    X_test_t = preprocessor.transform(X_test).astype(np.float32)
    transformed_names = extract_feature_names(preprocessor)

    # Scale regression target on training split only for stable neural convergence
    y_mean = float(np.mean(y_train)) if not is_classification else 0.0
    y_std = float(np.std(y_train)) if not is_classification else 1.0
    if y_std < 1e-6:
        y_std = 1.0

    y_train_scaled = ((y_train - y_mean) / y_std).astype(np.float32) if not is_classification else y_train
    y_val_scaled = ((y_val - y_mean) / y_std).astype(np.float32) if not is_classification else y_val

    hidden_layers = hp.get("hidden_layers", [128, 64, 32])
    if isinstance(hidden_layers, str):
        hidden_layers = [int(x.strip()) for x in hidden_layers.split(",") if x.strip()]
    dropout = float(hp.get("dropout", 0.2))
    lr = float(hp.get("learning_rate", 0.002))
    batch_size = max(16, int(hp.get("batch_size", 64)))
    epochs = max(5, min(120, int(hp.get("epochs", 30))))
    patience = max(3, int(hp.get("early_stopping_patience", 7)))
    optimizer_name = str(hp.get("optimizer", "adamw"))
    n_steps = int(hp.get("n_steps", 3))

    in_dim = X_train_t.shape[1]
    if architecture == "mlp":
        model: nn.Module = TabularMLP(in_dim, hidden_layers, output_dim=output_dim, dropout=dropout)
        model_kwargs = {"input_dim": in_dim, "hidden_dims": hidden_layers, "output_dim": output_dim, "dropout": dropout}
    elif architecture == "tabnet":
        n_d = int(hp.get("n_d", 24))
        n_a = int(hp.get("n_a", 24))
        model = TabularTabNet(in_dim, output_dim=output_dim, n_d=n_d, n_a=n_a, n_steps=n_steps)
        model_kwargs = {"input_dim": in_dim, "output_dim": output_dim, "n_d": n_d, "n_a": n_a, "n_steps": n_steps}
    else:
        raise ValueError(f"Unsupported supervised DL architecture '{architecture}'")

    model = model.to(device)
    optimizer = _get_optimizer(optimizer_name, model.parameters(), lr=lr)
    if is_classification and n_classes == 2:
        criterion: nn.Module = nn.BCEWithLogitsLoss()
    elif is_classification:
        criterion = nn.CrossEntropyLoss()
    else:
        criterion = nn.MSELoss()

    y_tr_tensor = torch.tensor(y_train_scaled, dtype=torch.long if (is_classification and n_classes > 2) else torch.float32)
    train_loader = DataLoader(
        TensorDataset(torch.tensor(X_train_t), y_tr_tensor),
        batch_size=batch_size,
        shuffle=True,
        drop_last=len(X_train_t) > batch_size and (len(X_train_t) % batch_size == 1),
    )

    X_val_tensor = torch.tensor(X_val_t, device=device)
    y_val_tensor = torch.tensor(
        y_val_scaled,
        dtype=torch.long if (is_classification and n_classes > 2) else torch.float32,
        device=device,
    )

    best_val_loss = float("inf")
    best_state = None
    no_improve = 0
    history: List[Dict[str, Any]] = []

    t0 = time.perf_counter()
    for epoch in range(1, epochs + 1):
        model.train()
        tr_loss_sum = 0.0
        tr_batches = 0
        for bx, by in train_loader:
            bx, by = bx.to(device), by.to(device)
            optimizer.zero_grad()
            if architecture == "tabnet":
                out, sparse_loss, _ = model.forward_with_masks(bx)
                loss = (
                    criterion(out.squeeze(-1), by) if (not is_classification or n_classes == 2) else criterion(out, by)
                ) + 1e-3 * sparse_loss
            else:
                out = model(bx)
                loss = criterion(out.squeeze(-1), by) if (not is_classification or n_classes == 2) else criterion(out, by)
            loss.backward()
            optimizer.step()
            tr_loss_sum += float(loss.item())
            tr_batches += 1

        model.eval()
        with torch.no_grad():
            val_out = model(X_val_tensor)
            val_loss = float(
                (criterion(val_out.squeeze(-1), y_val_tensor) if (not is_classification or n_classes == 2) else criterion(val_out, y_val_tensor)).item()
            )

        tr_loss_avg = tr_loss_sum / max(tr_batches, 1)
        history.append({"epoch": epoch, "train_loss": round(tr_loss_avg, 5), "val_loss": round(val_loss, 5)})

        if val_loss < best_val_loss - 1e-5:
            best_val_loss = val_loss
            best_state = {k: v.cpu().clone() for k, v in model.state_dict().items()}
            no_improve = 0
        else:
            no_improve += 1
            if no_improve >= patience:
                break

    train_duration = round(time.perf_counter() - t0, 3)
    if best_state is not None:
        model.load_state_dict(best_state)
    model.eval()

    # Measure inference latency on test split
    X_test_tensor = torch.tensor(X_test_t, device=device)
    t_inf0 = time.perf_counter()
    with torch.no_grad():
        if architecture == "tabnet":
            test_logits, _, explain_mask = model.forward_with_masks(X_test_tensor)
            mask_imp = explain_mask.mean(dim=0).cpu().numpy()
        else:
            test_logits = model(X_test_tensor)
            mask_imp = None
    inf_latency_ms = round(((time.perf_counter() - t_inf0) / max(len(X_test_t), 1)) * 1000.0, 4)

    # Feature importance: TabNet attention masks or input-gradient saliency for MLP
    if mask_imp is not None:
        total_m = float(mask_imp.sum()) or 1.0
        feat_importance = sorted(
            [{"feature": f, "importance": round(float(v / total_m), 5)} for f, v in zip(transformed_names, mask_imp)],
            key=lambda x: x["importance"],
            reverse=True,
        )[:20]
    else:
        X_grad = X_test_tensor[: min(200, len(X_test_tensor))].clone().detach().requires_grad_(True)
        out_g = model(X_grad)
        out_g.abs().sum().backward()
        grad_imp = X_grad.grad.abs().mean(dim=0).cpu().numpy()
        total_g = float(grad_imp.sum()) or 1.0
        feat_importance = sorted(
            [{"feature": f, "importance": round(float(v / total_g), 5)} for f, v in zip(transformed_names, grad_imp)],
            key=lambda x: x["importance"],
            reverse=True,
        )[:20]

    metrics_list: List[Dict[str, Any]] = []
    if is_classification:
        avg_mode = "binary" if n_classes == 2 else "weighted"
        for split_name, X_sp_np, y_sp in [("validation", X_val_t, y_val), ("test", X_test_t, y_test)]:
            with torch.no_grad():
                logits = model(torch.tensor(X_sp_np, device=device)).cpu()
            if n_classes == 2:
                probs = torch.sigmoid(logits.squeeze(-1)).numpy()
                preds = (probs >= 0.5).astype(int)
                roc_auc = round(float(roc_auc_score(y_sp, probs)), 4) if len(np.unique(y_sp)) > 1 else None
            else:
                probs = torch.softmax(logits, dim=-1).numpy()
                preds = np.argmax(probs, axis=1)
                try:
                    roc_auc = round(float(roc_auc_score(y_sp, probs, multi_class="ovr", average="weighted")), 4)
                except Exception:
                    roc_auc = None

            cm = confusion_matrix(y_sp, preds).tolist()
            details = {
                "training_history": history if split_name == "test" else [],
                "confusion_matrix": cm,
                "classes": label_encoder.classes_.tolist(),
                "feature_importance": feat_importance if split_name == "test" else [],
                "epochs_trained": len(history),
            }
            metrics_list.extend(
                [
                    {"split": split_name, "metric_name": "accuracy", "metric_value": round(float(accuracy_score(y_sp, preds)), 4), "details": details},
                    {"split": split_name, "metric_name": "precision", "metric_value": round(float(precision_score(y_sp, preds, average=avg_mode, zero_division=0)), 4), "details": {}},
                    {"split": split_name, "metric_name": "recall", "metric_value": round(float(recall_score(y_sp, preds, average=avg_mode, zero_division=0)), 4), "details": {}},
                    {"split": split_name, "metric_name": "f1_score", "metric_value": round(float(f1_score(y_sp, preds, average=avg_mode, zero_division=0)), 4), "details": {}},
                ]
            )
            if roc_auc is not None:
                metrics_list.append({"split": split_name, "metric_name": "roc_auc", "metric_value": roc_auc, "details": {}})
    else:
        for split_name, X_sp_np, y_sp in [("validation", X_val_t, y_val), ("test", X_test_t, y_test)]:
            with torch.no_grad():
                preds_scaled = model(torch.tensor(X_sp_np, device=device)).squeeze(-1).cpu().numpy()
            preds = preds_scaled * y_std + y_mean
            details = {
                "training_history": history if split_name == "test" else [],
                "feature_importance": feat_importance if split_name == "test" else [],
                "epochs_trained": len(history),
            }
            metrics_list.extend(
                [
                    {"split": split_name, "metric_name": "mae", "metric_value": round(float(mean_absolute_error(y_sp, preds)), 3), "details": details},
                    {"split": split_name, "metric_name": "rmse", "metric_value": round(float(np.sqrt(mean_squared_error(y_sp, preds))), 3), "details": {}},
                    {"split": split_name, "metric_name": "r2", "metric_value": round(float(r2_score(y_sp, preds)), 4), "details": {}},
                ]
            )

    art_id = uuid.uuid4().hex[:10]
    ckpt_path = _save_torch_checkpoint(
        f"artifacts/{org_id}/dl_{architecture}_{task_type}_{art_id}.pt",
        {
            "architecture": architecture,
            "model_kwargs": model_kwargs,
            "state_dict": {k: v.cpu() for k, v in model.state_dict().items()},
            "is_classification": is_classification,
            "n_classes": n_classes,
            "y_mean": y_mean,
            "y_std": y_std,
        },
    )
    prep_path = _save_joblib(
        f"artifacts/{org_id}/dl_{architecture}_{task_type}_{art_id}_prep.joblib",
        {
            "preprocessor": preprocessor,
            "feature_columns": feat_cols,
            "transformed_names": transformed_names,
            "label_encoder": label_encoder,
            "is_classification": is_classification,
            "task_type": task_type,
            "target_column": target,
            "X_background": X_train_t[: min(80, len(X_train_t))],
        },
    )

    flat_metrics = {f"{m['split']}_{m['metric_name']}": m["metric_value"] for m in metrics_list}
    mlflow_exp_id, mlflow_run_id = log_mlflow_run(
        experiment_name=f"nexusops_{org_id}_dl_{task_type}",
        run_name=f"dl_{architecture}_{task_type}",
        params={"architecture": architecture, "target": target, "epochs": len(history), "lr": lr, "batch_size": batch_size, "seed": random_seed},
        metrics={**flat_metrics, "training_duration_sec": train_duration, "inference_latency_ms": inf_latency_ms},
    )

    return {
        "task_type": task_type,
        "algorithm": architecture,
        "framework": "pytorch",
        "target_column": target,
        "feature_columns": feat_cols,
        "artifact_path": ckpt_path,
        "preprocessor_path": prep_path,
        "duration_sec": train_duration,
        "inference_latency_ms": inf_latency_ms,
        "mlflow_experiment_id": mlflow_exp_id,
        "mlflow_run_id": mlflow_run_id,
        "metrics": metrics_list,
    }


def train_denoising_autoencoder(
    df: pd.DataFrame,
    org_id: str,
    hyperparams: Optional[Dict[str, Any]] = None,
    random_seed: int = 42,
) -> Dict[str, Any]:
    _set_seed(random_seed)
    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    role_map = resolve_role_map(df)
    hp = hyperparams or {}

    num_cols = [
        c for c in df.select_dtypes(include=[np.number]).columns
        if not c.lower().endswith("_id") and c != role_map.get("churn_label") and df[c].nunique(dropna=True) > 3
    ]
    if len(num_cols) < 2:
        raise ValueError("Denoising Autoencoder requires at least 2 continuous numeric columns.")

    work = df.copy()
    X_raw = work[num_cols].copy()
    medians = X_raw.median()
    X_filled = X_raw.fillna(medians)

    X_train_df, X_val_df = train_test_split(X_filled, test_size=0.2, random_state=random_seed)
    scaler = StandardScaler()
    X_train_s = scaler.fit_transform(X_train_df.values).astype(np.float32)
    X_val_s = scaler.transform(X_val_df.values).astype(np.float32)
    X_all_s = scaler.transform(X_filled.values).astype(np.float32)

    latent_dim = max(2, min(int(hp.get("latent_dim", max(2, len(num_cols) // 2))), len(num_cols)))
    noise_std = float(hp.get("noise_std", 0.15))
    lr = float(hp.get("learning_rate", 0.002))
    batch_size = max(16, int(hp.get("batch_size", 64)))
    epochs = max(5, min(100, int(hp.get("epochs", 25))))
    threshold_pct = float(hp.get("threshold_percentile", 96.0))

    model = DenoisingAutoencoder(input_dim=len(num_cols), latent_dim=latent_dim, noise_std=noise_std).to(device)
    optimizer = _get_optimizer(str(hp.get("optimizer", "adamw")), model.parameters(), lr=lr)
    criterion = nn.MSELoss()

    train_loader = DataLoader(
        TensorDataset(torch.tensor(X_train_s)),
        batch_size=batch_size,
        shuffle=True,
        drop_last=len(X_train_s) > batch_size and (len(X_train_s) % batch_size == 1),
    )
    X_val_tensor = torch.tensor(X_val_s, device=device)

    history: List[Dict[str, Any]] = []
    best_val = float("inf")
    best_state = None
    t0 = time.perf_counter()

    for epoch in range(1, epochs + 1):
        model.train()
        tr_sum = 0.0
        steps = 0
        for (bx,) in train_loader:
            bx = bx.to(device)
            optimizer.zero_grad()
            recon = model(bx)
            loss = criterion(recon, bx)
            loss.backward()
            optimizer.step()
            tr_sum += float(loss.item())
            steps += 1

        model.eval()
        with torch.no_grad():
            val_recon = model(X_val_tensor)
            val_loss = float(criterion(val_recon, X_val_tensor).item())

        history.append({"epoch": epoch, "train_loss": round(tr_sum / max(steps, 1), 5), "val_loss": round(val_loss, 5)})
        if val_loss < best_val:
            best_val = val_loss
            best_state = {k: v.cpu().clone() for k, v in model.state_dict().items()}

    train_duration = round(time.perf_counter() - t0, 3)
    if best_state is not None:
        model.load_state_dict(best_state)

    t_inf0 = time.perf_counter()
    row_mse_t, feat_sq_t = model.reconstruction_errors(torch.tensor(X_all_s, device=device))
    inf_latency_ms = round(((time.perf_counter() - t_inf0) / max(len(X_all_s), 1)) * 1000.0, 4)

    row_mse = row_mse_t.cpu().numpy()
    feat_sq = feat_sq_t.cpu().numpy()
    threshold = float(np.percentile(row_mse, threshold_pct))

    # Build histogram of reconstruction errors
    counts, edges = np.histogram(np.clip(row_mse, 0, np.percentile(row_mse, 99.5)), bins=15)
    error_histogram = [
        {"bin": f"{round(float(edges[i]), 3)}–{round(float(edges[i+1]), 3)}", "count": int(counts[i])}
        for i in range(len(counts))
    ]

    ref_col = role_map.get("order_id") or role_map.get("customer_id")
    flagged_idx = np.where(row_mse >= threshold)[0]
    top_idx = np.argsort(-row_mse)
    keep_idx = list(dict.fromkeys(list(flagged_idx[:120]) + list(top_idx[:35])))

    anomaly_records: List[Dict[str, Any]] = []
    for idx in keep_idx:
        err_vec = feat_sq[idx]
        total_err = float(err_vec.sum()) or 1e-8
        top_fi = np.argsort(-err_vec)[:3]
        contribs = [
            {
                "feature": num_cols[fi],
                "value": round(float(X_filled.iloc[idx, fi]), 3),
                "reconstruction_mse": round(float(err_vec[fi]), 4),
                "share_pct": round(float(err_vec[fi] / total_err) * 100.0, 1),
            }
            for fi in top_fi
        ]
        ref_val = str(work.iloc[idx][ref_col]) if ref_col and ref_col in work.columns else f"ROW-{idx}"
        is_anom = bool(row_mse[idx] >= threshold)
        top_c = contribs[0]
        expl = (
            f"Autoencoder reconstruction error MSE={round(float(row_mse[idx]), 4)} "
            f"(threshold={round(threshold, 4)}). Primary reconstruction divergence in {top_c['feature']} "
            f"({top_c['share_pct']}% of error). Statistical anomaly requires human review; not labeled as fraud."
        )
        anomaly_records.append(
            {
                "record_ref": ref_val,
                "detector": "denoising_autoencoder",
                "anomaly_score": round(float(row_mse[idx]), 5),
                "threshold": round(threshold, 5),
                "is_anomaly": is_anom,
                "contributing_features": contribs,
                "explanation_text": expl,
            }
        )

    art_id = uuid.uuid4().hex[:10]
    ckpt_path = _save_torch_checkpoint(
        f"artifacts/{org_id}/dl_autoencoder_{art_id}.pt",
        {
            "architecture": "denoising_autoencoder",
            "model_kwargs": {"input_dim": len(num_cols), "latent_dim": latent_dim, "noise_std": noise_std},
            "state_dict": {k: v.cpu() for k, v in model.state_dict().items()},
            "threshold": threshold,
        },
    )
    prep_path = _save_joblib(
        f"artifacts/{org_id}/dl_autoencoder_{art_id}_prep.joblib",
        {"scaler": scaler, "feature_columns": num_cols, "medians": medians.to_dict()},
    )

    anom_count = int((row_mse >= threshold).sum())
    anom_rate = round((anom_count / max(len(work), 1)) * 100.0, 2)

    mlflow_exp_id, mlflow_run_id = log_mlflow_run(
        experiment_name=f"nexusops_{org_id}_dl_anomaly",
        run_name="dl_denoising_autoencoder",
        params={"latent_dim": latent_dim, "noise_std": noise_std, "epochs": epochs, "threshold_pct": threshold_pct},
        metrics={"best_val_mse": best_val, "flagged_anomalies": float(anom_count), "anomaly_rate_pct": anom_rate},
    )

    return {
        "task_type": "anomaly",
        "algorithm": "denoising_autoencoder",
        "framework": "pytorch",
        "target_column": None,
        "feature_columns": num_cols,
        "artifact_path": ckpt_path,
        "preprocessor_path": prep_path,
        "duration_sec": train_duration,
        "inference_latency_ms": inf_latency_ms,
        "mlflow_experiment_id": mlflow_exp_id,
        "mlflow_run_id": mlflow_run_id,
        "metrics": [
            {
                "split": "validation",
                "metric_name": "reconstruction_mse",
                "metric_value": round(best_val, 5),
                "details": {"training_history": history, "error_histogram": error_histogram, "threshold": round(threshold, 5)},
            },
            {"split": "full", "metric_name": "flagged_anomalies", "metric_value": float(anom_count), "details": {}},
            {"split": "full", "metric_name": "anomaly_rate_pct", "metric_value": anom_rate, "details": {}},
        ],
        "anomaly_records": anomaly_records,
    }


def predict_with_dl_artifact(
    ckpt_path: str,
    prep_path: str,
    records: List[Dict[str, Any]],
) -> Dict[str, Any]:
    ckpt_bytes = storage_backend.read_bytes(ckpt_path)
    ckpt = torch.load(io.BytesIO(ckpt_bytes), map_location="cpu", weights_only=False)
    prep_bytes = storage_backend.read_bytes(prep_path)
    prep_bundle = joblib.load(io.BytesIO(prep_bytes))

    arch = ckpt["architecture"]
    kwargs = ckpt["model_kwargs"]
    if arch == "mlp":
        model: nn.Module = TabularMLP(**kwargs)
    elif arch == "tabnet":
        model = TabularTabNet(**kwargs)
    elif arch == "denoising_autoencoder":
        model = DenoisingAutoencoder(**kwargs)
    else:
        raise ValueError(f"Unknown DL architecture '{arch}'")

    model.load_state_dict(ckpt["state_dict"])
    model.eval()

    feature_cols: List[str] = prep_bundle["feature_columns"]
    input_df = pd.DataFrame(records)
    for col in feature_cols:
        if col not in input_df.columns:
            input_df[col] = np.nan

    t0 = time.perf_counter()
    if arch == "denoising_autoencoder":
        medians = prep_bundle["medians"]
        X_filled = input_df[feature_cols].fillna(medians).values
        X_s = prep_bundle["scaler"].transform(X_filled).astype(np.float32)
        row_mse, _ = model.reconstruction_errors(torch.tensor(X_s))
        latency_ms = round(((time.perf_counter() - t0) / max(len(records), 1)) * 1000.0, 4)
        thresh = float(ckpt.get("threshold", 1.0))
        preds = [
            {
                "row_index": i,
                "predicted_value": round(float(row_mse[i].item()), 5),
                "predicted_label": "Anomaly" if float(row_mse[i].item()) >= thresh else "Normal",
                "probability": None,
                "risk_tier": "Flagged" if float(row_mse[i].item()) >= thresh else "Normal",
            }
            for i in range(len(records))
        ]
        return {"inference_latency_ms": latency_ms, "feature_columns": feature_cols, "predictions": preds}

    X_t = prep_bundle["preprocessor"].transform(input_df[feature_cols]).astype(np.float32)
    with torch.no_grad():
        logits = model(torch.tensor(X_t))
    latency_ms = round(((time.perf_counter() - t0) / max(len(records), 1)) * 1000.0, 4)

    is_cls = ckpt["is_classification"]
    n_classes = ckpt["n_classes"]
    label_encoder = prep_bundle.get("label_encoder")

    outputs: List[Dict[str, Any]] = []
    if is_cls:
        if n_classes == 2:
            probs = torch.sigmoid(logits.squeeze(-1)).numpy()
            pred_idx = (probs >= 0.5).astype(int)
        else:
            probs_mat = torch.softmax(logits, dim=-1).numpy()
            pred_idx = np.argmax(probs_mat, axis=1)
            probs = np.max(probs_mat, axis=1)
        for i in range(len(records)):
            lbl = str(label_encoder.inverse_transform([int(pred_idx[i])])[0]) if label_encoder else str(int(pred_idx[i]))
            outputs.append(
                {
                    "row_index": i,
                    "predicted_value": float(pred_idx[i]),
                    "predicted_label": lbl,
                    "probability": round(float(probs[i]), 4),
                    "risk_tier": (
                        "High Risk" if probs[i] >= 0.65 else ("Moderate Risk" if probs[i] >= 0.35 else "Low Risk")
                    )
                    if prep_bundle.get("task_type") == "churn"
                    else None,
                }
            )
    else:
        y_mean = float(ckpt.get("y_mean", 0.0))
        y_std = float(ckpt.get("y_std", 1.0))
        vals = logits.squeeze(-1).numpy() * y_std + y_mean
        for i in range(len(records)):
            outputs.append(
                {
                    "row_index": i,
                    "predicted_value": round(float(vals[i]), 2),
                    "predicted_label": None,
                    "probability": None,
                    "risk_tier": None,
                }
            )

    return {"inference_latency_ms": latency_ms, "feature_columns": feature_cols, "predictions": outputs}

