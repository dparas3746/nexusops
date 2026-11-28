from pathlib import Path
import numpy as np
import pandas as pd


def ensure_demo_datasets(demo_dir: Path, seed: int = 42) -> dict[str, Path]:
    """
    Generate two clearly labeled, reproducible demonstration CSVs if not already present:
    1. demo_enterprise_retail_ops.csv: Full enterprise schema with unit_cost, operating_cost,
       stock_on_hand, reorder_point, churn_label, future_12m_value, and profitability_tier.
    2. demo_olist_ecommerce_orders.csv: Mirrors Olist Brazilian E-Commerce columns (intentionally
       lacking churn_label, unit_cost, operating_cost, and stock_on_hand so data-requirement
       guardrails can be demonstrated honestly).
    """
    demo_dir.mkdir(parents=True, exist_ok=True)
    ent_path = demo_dir / "demo_enterprise_retail_ops.csv"
    olist_path = demo_dir / "demo_olist_ecommerce_orders.csv"

    if not ent_path.exists():
        _generate_enterprise_demo(ent_path, seed=seed)
    if not olist_path.exists():
        _generate_olist_demo(olist_path, seed=seed + 1)

    return {"enterprise_retail": ent_path, "olist_ecommerce": olist_path}


def _generate_enterprise_demo(path: Path, seed: int = 42) -> None:
    rng = np.random.default_rng(seed)
    n = 3500

    categories = [
        ("Cloud Infrastructure", 1800, 920, 0.22),
        ("Enterprise Security", 2400, 1050, 0.18),
        ("Data Analytics Suite", 1500, 620, 0.20),
        ("Supply Chain IoT", 1200, 740, 0.25),
        ("Collaboration SaaS", 950, 410, 0.16),
    ]
    regions = ["North America", "EMEA", "APAC", "LATAM", "India"]
    region_weights = [0.30, 0.24, 0.20, 0.10, 0.16]

    n_customers = 650
    cust_ids = [f"CUST-{i:04d}" for i in range(1, n_customers + 1)]
    cust_tenure = rng.integers(2, 60, size=n_customers)
    cust_tickets = rng.poisson(1.8, size=n_customers)
    cust_avg_gap = rng.uniform(12, 95, size=n_customers)
    cust_freq = np.clip((60.0 / (cust_avg_gap + 5)) * rng.uniform(0.6, 1.5, size=n_customers), 1, 24).astype(int)

    # Underlying churn propensity driven by observable behavioral features + noise (no leakage)
    churn_logit = (
        -1.35
        + 0.42 * cust_tickets
        + 0.028 * cust_avg_gap
        - 0.035 * cust_tenure
        - 0.14 * cust_freq
        + rng.normal(0, 0.55, size=n_customers)
    )
    churn_prob = 1.0 / (1.0 + np.exp(-churn_logit))
    cust_churn = (rng.uniform(0, 1, size=n_customers) < churn_prob).astype(int)

    products = []
    for c_idx, (cat, base_p, base_c, op_ratio) in enumerate(categories):
        for p_i in range(1, 5):
            pid = f"PRD-{c_idx+1}{p_i:02d}"
            pname = f"{cat.split()[0]} Pro Tier {p_i}"
            up = round(base_p * (0.75 + 0.18 * p_i), 2)
            uc = round(base_c * (0.72 + 0.19 * p_i), 2)
            reorder = int(rng.integers(35, 110))
            # Make ~22% of SKUs low-stock / at-risk
            stock = int(reorder * rng.uniform(0.35, 0.95)) if (p_i == 4) else int(reorder * rng.uniform(1.1, 3.2))
            lead_time = int(rng.integers(4, 21))
            holding = round(uc * 0.04, 2)
            products.append((pid, pname, cat, up, uc, op_ratio, stock, reorder, lead_time, holding))

    start_date = pd.Timestamp("2024-01-01")
    order_dates = start_date + pd.to_timedelta(rng.integers(0, 700, size=n), unit="D")

    rows = []
    for idx in range(n):
        c_i = int(rng.integers(0, n_customers))
        prod = products[int(rng.integers(0, len(products)))]
        pid, pname, cat, up, uc, op_ratio, stock, reorder, lead_time, holding = prod
        region = str(rng.choice(regions, p=region_weights))

        qty = int(rng.integers(1, 14))
        discount_pct = float(np.round(np.clip(rng.beta(1.8, 9.5) * 45.0, 0.0, 42.0), 2))
        unit_price = float(np.round(up * rng.uniform(0.95, 1.06), 2))
        unit_cost = float(np.round(uc * rng.uniform(0.96, 1.05), 2))

        gross = qty * unit_price
        revenue = float(np.round(gross * (1.0 - discount_pct / 100.0), 2))
        cogs = qty * unit_cost
        operating_cost = float(np.round(revenue * op_ratio + rng.uniform(15, 75), 2))
        profit = float(np.round(revenue - cogs - operating_cost, 2))
        margin = profit / max(revenue, 1.0)

        if margin >= 0.24:
            profit_tier = "High"
        elif margin >= 0.08:
            profit_tier = "Medium"
        else:
            profit_tier = "Low"

        tenure = int(cust_tenure[c_i])
        freq = int(cust_freq[c_i])
        gap = float(np.round(cust_avg_gap[c_i], 1))
        tickets = int(cust_tickets[c_i])
        churn = int(cust_churn[c_i])

        # Future 12-month value driven by customer activity + non-churn + unit economics + noise
        future_12m = float(
            np.round(
                max(
                    0.0,
                    (1.0 - 0.72 * churn) * (freq * unit_price * 1.45 + tenure * 85.0 - tickets * 190.0)
                    + rng.normal(0, 850.0),
                ),
                2,
            )
        )

        # Inject minor realistic data quality imperfections (~1.5% category spacing/casing, ~1% outliers)
        cat_val = f" {cat.lower()} " if rng.random() < 0.015 else cat
        if rng.random() < 0.012:
            discount_pct = float(np.round(rng.uniform(34.0, 48.0), 2))
            revenue = float(np.round(gross * (1.0 - discount_pct / 100.0), 2))
            profit = float(np.round(revenue - cogs - operating_cost, 2))

        rows.append(
            {
                "order_id": f"ORD-{100000 + idx}",
                "order_date": order_dates[idx].strftime("%Y-%m-%d"),
                "customer_id": cust_ids[c_i],
                "region": region,
                "product_id": pid,
                "product_name": pname,
                "category": cat_val,
                "quantity": qty,
                "unit_price": unit_price,
                "unit_cost": unit_cost,
                "discount_pct": discount_pct,
                "operating_cost": operating_cost,
                "revenue": revenue,
                "profit": profit,
                "stock_on_hand": stock,
                "reorder_point": reorder,
                "lead_time_days": lead_time,
                "holding_cost": holding,
                "customer_tenure_months": tenure,
                "order_frequency": freq,
                "avg_days_between_orders": gap,
                "support_tickets": tickets,
                "churn_label": churn,
                "future_12m_value": future_12m,
                "profitability_tier": profit_tier,
            }
        )

    df = pd.DataFrame(rows)

    # Inject ~1.8% missing values in non-key columns and ~1% duplicate rows to showcase Data Quality Center
    for col in ["discount_pct", "operating_cost", "region", "review_note" if "review_note" in df.columns else "avg_days_between_orders"]:
        mask = rng.random(len(df)) < 0.018
        df.loc[mask, col] = np.nan

    dup_sample = df.sample(n=32, random_state=seed)
    df = pd.concat([df, dup_sample], ignore_index=True)
    df.to_csv(path, index=False)


def _generate_olist_demo(path: Path, seed: int = 43) -> None:
    rng = np.random.default_rng(seed)
    n = 3500

    categories = [
        "bed_bath_table",
        "health_beauty",
        "sports_leisure",
        "computers_accessories",
        "furniture_decor",
        "housewares",
        "watches_gifts",
        "telephony",
    ]
    states = ["SP", "RJ", "MG", "RS", "PR", "SC", "BA", "DF"]
    state_weights = [0.40, 0.14, 0.13, 0.07, 0.07, 0.06, 0.07, 0.06]
    cities = {
        "SP": "sao paulo",
        "RJ": "rio de janeiro",
        "MG": "belo horizonte",
        "RS": "porto alegre",
        "PR": "curitiba",
        "SC": "florianopolis",
        "BA": "salvador",
        "DF": "brasilia",
    }
    pay_types = ["credit_card", "boleto", "voucher", "debit_card"]
    pay_weights = [0.73, 0.19, 0.05, 0.03]

    start_ts = pd.Timestamp("2017-01-15")
    timestamps = start_ts + pd.to_timedelta(rng.integers(0, 590, size=n), unit="D")
    cust_pool = [f"ol_cust_{i:04d}" for i in range(1, 2100)]
    prod_pool = [(f"ol_prod_{i:03d}", categories[i % len(categories)], float(rng.uniform(35, 680))) for i in range(1, 121)]

    rows = []
    for idx in range(n):
        st = str(rng.choice(states, p=state_weights))
        pid, cat, base_p = prod_pool[int(rng.integers(0, len(prod_pool)))]
        price = float(np.round(base_p * rng.uniform(0.85, 1.2), 2))
        freight = float(np.round(rng.uniform(10.0, 48.0), 2))
        pay_val = float(np.round(price + freight, 2))
        delivery_days = float(np.round(np.clip(rng.gamma(3.2, 3.8), 2.0, 45.0), 1))
        is_late = 1 if delivery_days > 21.0 else 0
        rev_score = int(np.clip(round(4.6 - 1.6 * is_late + rng.normal(0, 0.8)), 1, 5))

        rows.append(
            {
                "order_id": f"OL-{200000 + idx}",
                "order_item_id": 1,
                "customer_unique_id": str(rng.choice(cust_pool)),
                "customer_state": st,
                "customer_city": cities[st],
                "product_id": pid,
                "product_category_english": cat,
                "seller_id": f"ol_sell_{int(rng.integers(1, 65)):03d}",
                "order_status": "delivered" if rng.random() < 0.96 else "canceled",
                "order_purchase_timestamp": timestamps[idx].strftime("%Y-%m-%d %H:%M:%S"),
                "price": price,
                "freight_value": freight,
                "payment_value": pay_val,
                "payment_type": str(rng.choice(pay_types, p=pay_weights)),
                "payment_installments": int(rng.integers(1, 11)),
                "review_score": rev_score,
                "product_weight_g": float(np.round(rng.uniform(180, 6500), 0)),
                "delivery_days": delivery_days,
                "is_late_delivery": is_late,
            }
        )

    df = pd.DataFrame(rows)
    for col in ["review_score", "delivery_days", "product_weight_g"]:
        df.loc[rng.random(len(df)) < 0.015, col] = np.nan
    df.to_csv(path, index=False)

