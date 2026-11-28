from typing import Any, Dict, Optional
import mlflow

from app.core.config import get_settings


def log_mlflow_run(
    experiment_name: str,
    run_name: str,
    params: Dict[str, Any],
    metrics: Dict[str, float],
    tags: Optional[Dict[str, str]] = None,
) -> tuple[Optional[str], Optional[str]]:
    """Log training parameters and metrics to MLflow without failing training if tracking URI is unavailable."""
    settings = get_settings()
    try:
        mlflow.set_tracking_uri(settings.MLFLOW_TRACKING_URI)
        mlflow.set_experiment(experiment_name)
        with mlflow.start_run(run_name=run_name) as run:
            clean_params = {
                k: str(v)[:240] for k, v in params.items() if v is not None
            }
            if clean_params:
                mlflow.log_params(clean_params)
            for mk, mv in metrics.items():
                if isinstance(mv, (int, float)) and not (mv != mv):
                    mlflow.log_metric(mk, float(mv))
            if tags:
                mlflow.set_tags(tags)
            return run.info.experiment_id, run.info.run_id
    except Exception:
        return None, None

