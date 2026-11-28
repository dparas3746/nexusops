from pathlib import Path
from typing import Dict, Tuple
import pandas as pd

REQUIRED_OLIST_FILES = [
    "olist_orders_dataset.csv",
    "olist_order_items_dataset.csv",
    "olist_order_payments_dataset.csv",
    "olist_order_reviews_dataset.csv",
    "olist_customers_dataset.csv",
    "olist_products_dataset.csv",
    "olist_sellers_dataset.csv",
    "product_category_name_translation.csv",
]


def run_olist_etl(raw_dir: Path, output_dir: Path) -> Dict[str, object]:
    """
    Join official Kaggle Olist Brazilian E-Commerce relational CSVs into:
    1. olist_analytical_orders.csv (order-item grain with documented derived delivery columns)
    2. olist_customer_features.csv (customer-level RFM & review aggregates)

    Raises FileNotFoundError with explicit missing file list if Kaggle Olist CSVs are not present.
    """
    missing = [f for f in REQUIRED_OLIST_FILES if not (raw_dir / f).exists()]
    if missing:
        raise FileNotFoundError(
            "Official Kaggle Olist CSVs were not found in data/raw/olist/. "
            f"Missing files: {', '.join(missing)}. "
            "Download from https://www.kaggle.com/datasets/olistbr/brazilian-ecommerce and place them in data/raw/olist/, "
            "or use the clearly labeled Demonstration Mode datasets."
        )

    orders = pd.read_csv(raw_dir / "olist_orders_dataset.csv")
    items = pd.read_csv(raw_dir / "olist_order_items_dataset.csv")
    payments = pd.read_csv(raw_dir / "olist_order_payments_dataset.csv")
    reviews = pd.read_csv(raw_dir / "olist_order_reviews_dataset.csv")
    customers = pd.read_csv(raw_dir / "olist_customers_dataset.csv")
    products = pd.read_csv(raw_dir / "olist_products_dataset.csv")
    sellers = pd.read_csv(raw_dir / "olist_sellers_dataset.csv")
    translation = pd.read_csv(raw_dir / "product_category_name_translation.csv")

    # Aggregate payments and reviews to order_id grain before merging so item prices aren't multiplied
    pay_agg = (
        payments.groupby("order_id", as_index=False)
        .agg(
            payment_value=("payment_value", "sum"),
            payment_installments=("payment_installments", "max"),
            payment_type=("payment_type", "first"),
        )
    )
    rev_agg = (
        reviews.groupby("order_id", as_index=False)
        .agg(review_score=("review_score", "mean"))
    )

    products = products.merge(translation, on="product_category_name", how="left")
    products["product_category_english"] = (
        products["product_category_name_english"]
        .fillna(products["product_category_name"])
        .fillna("uncategorized")
    )

    df = (
        items.merge(orders, on="order_id", how="inner")
        .merge(
            customers[["customer_id", "customer_unique_id", "customer_city", "customer_state"]],
            on="customer_id",
            how="left",
        )
        .merge(
            products[["product_id", "product_category_english", "product_weight_g"]],
            on="product_id",
            how="left",
        )
        .merge(
            sellers[["seller_id", "seller_state"]],
            on="seller_id",
            how="left",
        )
        .merge(pay_agg, on="order_id", how="left")
        .merge(rev_agg, on="order_id", how="left")
    )

    purchase_ts = pd.to_datetime(df["order_purchase_timestamp"], errors="coerce")
    delivered_ts = pd.to_datetime(df["order_delivered_customer_date"], errors="coerce")
    est_ts = pd.to_datetime(df["order_estimated_delivery_date"], errors="coerce")

    df["delivery_days"] = (delivered_ts - purchase_ts).dt.total_seconds() / 86400.0
    df["is_late_delivery"] = (delivered_ts > est_ts).astype("Int64")

    analytical_cols = [
        "order_id",
        "order_item_id",
        "customer_unique_id",
        "customer_state",
        "customer_city",
        "product_id",
        "product_category_english",
        "seller_id",
        "seller_state",
        "order_status",
        "order_purchase_timestamp",
        "price",
        "freight_value",
        "payment_value",
        "payment_type",
        "payment_installments",
        "review_score",
        "product_weight_g",
        "delivery_days",
        "is_late_delivery",
    ]
    analytical_df = df[analytical_cols].copy()

    # Customer-level derived RFM dataset
    df["_purchase_dt"] = purchase_ts
    max_dt = df["_purchase_dt"].max()
    cust_df = (
        df.groupby(["customer_unique_id", "customer_state"], as_index=False)
        .agg(
            total_spend=("price", "sum"),
            total_freight=("freight_value", "sum"),
            order_count=("order_id", "nunique"),
            avg_review_score=("review_score", "mean"),
            avg_installments=("payment_installments", "mean"),
            distinct_categories=("product_category_english", "nunique"),
            first_order=("_purchase_dt", "min"),
            last_order=("_purchase_dt", "max"),
            avg_delivery_days=("delivery_days", "mean"),
        )
    )
    cust_df["avg_order_value"] = cust_df["total_spend"] / cust_df["order_count"].clip(lower=1)
    cust_df["days_since_first_order"] = (max_dt - cust_df["first_order"]).dt.days
    cust_df["days_since_last_order"] = (max_dt - cust_df["last_order"]).dt.days
    cust_df = cust_df.drop(columns=["first_order", "last_order"])

    output_dir.mkdir(parents=True, exist_ok=True)
    orders_path = output_dir / "olist_analytical_orders.csv"
    cust_path = output_dir / "olist_customer_features.csv"
    analytical_df.to_csv(orders_path, index=False)
    cust_df.to_csv(cust_path, index=False)

    return {
        "orders_path": str(orders_path),
        "customer_features_path": str(cust_path),
        "orders_rows": len(analytical_df),
        "customer_rows": len(cust_df),
        "derived_columns": ["delivery_days", "is_late_delivery"],
        "notes": (
            "Olist does not natively include COGS, operating expenses, inventory stock levels, "
            "or subscription churn labels. Those modules remain guarded unless supplied."
        ),
    }

