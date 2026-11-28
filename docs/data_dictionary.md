# NexusOps Data Dictionary & Honesty Matrix

## 1. Primary Dataset: Olist Brazilian E-Commerce (`olist_analytical_orders.csv`)

Produced by `backend/app/data/olist_etl.py` joining 8 Kaggle Olist CSV tables at order-item grain:

| Column | Type | Origin | Description |
| :--- | :--- | :--- | :--- |
| `order_id` | string | Native | Unique order identifier |
| `order_item_id` | int | Native | Item sequence within order |
| `customer_unique_id` | string | Native | Unique customer key across orders |
| `customer_state` | string | Native | Brazilian state code (region role) |
| `customer_city` | string | Native | Customer city |
| `product_id` | string | Native | Product identifier |
| `product_category_english` | string | Translated | English product category |
| `seller_id` / `seller_state` | string | Native | Fulfillment seller & state |
| `order_status` | string | Native | `delivered`, `canceled`, etc. |
| `order_purchase_timestamp` | datetime | Native | Purchase timestamp |
| `price` | float | Native | Gross item revenue |
| `freight_value` | float | Native | Item shipping fee |
| `payment_value` | float | Aggregated | Order-level payment sum |
| `payment_type` / `payment_installments` | string / int | Aggregated | Payment method & max installments |
| `review_score` | float | Aggregated | Mean customer review score (1–5) |
| `product_weight_g` | float | Native | Product weight in grams |
| `delivery_days` | float | **Derived** | `(delivered_ts - purchase_ts) / 86400` |
| `is_late_delivery` | int (0/1) | **Derived** | `1` if `delivered_ts > estimated_ts` |

### Olist Honesty Guardrails
- Olist does **not** include `unit_cost`, `operating_cost`, `stock_on_hand`, `reorder_point`, or native `churn_label`.
- When an Olist dataset is active, NexusOps explicitly disables Gross Profit, Inventory Risk, Inventory Reorder Optimization, and Churn Prediction with clear data-requirement notices rather than fabricating targets.

---

## 2. Labeled Enterprise Demonstration Dataset (`demo_enterprise_retail_ops.csv`)

Generated reproducibly (`seed=42`) by `backend/app/data/demo_datasets.py` and clearly badged `demo_synthetic`:

| Column | Semantic Role | Description |
| :--- | :--- | :--- |
| `order_id`, `order_date` | `order_id`, `order_date` | Transaction identifier & purchase date |
| `customer_id`, `region` | `customer_id`, `region` | Customer identifier & sales territory |
| `product_id`, `product_name`, `category` | `product_*`, `category` | SKU metadata & business line |
| `quantity`, `unit_price`, `unit_cost` | `quantity`, `unit_price`, `unit_cost` | Units sold, price, and unit COGS |
| `discount_pct`, `operating_cost` | `discount`, `operating_cost` | Applied discount % & allocated opex |
| `revenue`, `profit` | `revenue`, `profit` | Net revenue and net profit |
| `stock_on_hand`, `reorder_point`, `lead_time_days`, `holding_cost` | inventory roles | SKU stock & replenishment parameters |
| `customer_tenure_months`, `order_frequency`, `avg_days_between_orders`, `support_tickets` | behavioral features | Customer engagement drivers |
| `churn_label` | `churn_label` | Observed binary churn target (0/1) |
| `future_12m_value` | `future_12m_value` | Forward 12-month customer value target |
| `profitability_tier` | `profitability_tier` | `High`, `Medium`, `Low` margin class |

