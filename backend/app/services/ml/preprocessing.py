from typing import List, Tuple
import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.impute import SimpleImputer
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler

ID_LIKE_KEYWORDS = ("id", "order_id", "customer_id", "customer_unique_id", "product_id", "seller_id", "date", "timestamp")


def select_feature_columns(
    df: pd.DataFrame,
    target_col: str,
    explicit_features: List[str] | None = None,
    leakage_cols: List[str] | None = None,
) -> List[str]:
    exclude = {target_col}
    if leakage_cols:
        exclude.update(leakage_cols)

    if explicit_features:
        return [c for c in explicit_features if c in df.columns and c not in exclude]

    selected: List[str] = []
    for col in df.columns:
        if col in exclude:
            continue
        low = col.lower()
        if any(low == k or low.endswith("_id") or "date" in low or "timestamp" in low for k in ID_LIKE_KEYWORDS):
            continue
        # Skip high-cardinality text columns
        if df[col].dtype == object and df[col].nunique(dropna=True) > 40:
            continue
        selected.append(col)
    return selected


def build_preprocessor(X_train: pd.DataFrame) -> Tuple[ColumnTransformer, List[str], List[str]]:
    """
    Build a ColumnTransformer from training data only (never fitted on full dataset).
    """
    num_cols = X_train.select_dtypes(include=[np.number]).columns.tolist()
    cat_cols = [c for c in X_train.columns if c not in num_cols]

    transformers = []
    if num_cols:
        num_pipe = Pipeline(
            steps=[
                ("imputer", SimpleImputer(strategy="median")),
                ("scaler", StandardScaler()),
            ]
        )
        transformers.append(("num", num_pipe, num_cols))
    if cat_cols:
        cat_pipe = Pipeline(
            steps=[
                ("imputer", SimpleImputer(strategy="most_frequent")),
                ("encoder", OneHotEncoder(handle_unknown="ignore", sparse_output=False)),
            ]
        )
        transformers.append(("cat", cat_pipe, cat_cols))

    preprocessor = ColumnTransformer(transformers=transformers, remainder="drop")
    return preprocessor, num_cols, cat_cols


def extract_feature_names(preprocessor: ColumnTransformer) -> List[str]:
    names: List[str] = []
    for name, trans, cols in preprocessor.transformers_:
        if name == "num":
            names.extend(list(cols))
        elif name == "cat":
            encoder = trans.named_steps["encoder"]
            names.extend(encoder.get_feature_names_out(cols).tolist())
    return names

