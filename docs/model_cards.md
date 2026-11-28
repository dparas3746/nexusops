# NexusOps Model Cards

## 1. Customer Segmentation (`KMeans` / `AgglomerativeClustering` + `PCA`)
- **Purpose**: Group customers by standardized RFM & profitability metrics (`total_spend`, `order_count`, `avg_order_value`, optional `estimated_profit`).
- **Metrics**: Silhouette Score, Davies-Bouldin Index, Inertia.
- **Honesty Safeguard**: Segment names (*High-Value Champions*, *Regular Loyalists*, *Occasional Buyers*, *Low-Value / At-Risk*) are assigned strictly by ranking actual cluster centroids on spend and order frequency.

## 2. Customer Churn Risk (`LogisticRegression`, `RandomForest`, `XGBoost`, `CatBoost`)
- **Purpose**: Estimate customer churn probability on datasets containing an observed `churn_label`.
- **Protocol**: Stratified 70/15/15 split; preprocessing fitted solely on training fold; 3-fold CV on train split.
- **Metrics**: Accuracy, Precision, Recall, F1, ROC-AUC, Confusion Matrix.
- **Limitation**: Blocked on datasets without `churn_label` (e.g., Olist) to prevent fabricated targets.

## 3. Customer Lifetime Value Estimation (`Ridge`, `RandomForest`, `XGBoost`, `GradientBoosting`, `CatBoost`)
- **Purpose**: Predict forward customer value (`future_12m_value` or split-window future spend).
- **Metrics**: MAE, RMSE, $R^2$.
- **Important Distinction**: UI & reports always distinguish *Estimated CLV* from *Historical Customer Spend*.

## 4. Business Anomaly Detection (`IsolationForest` & `PyTorch DenoisingAutoencoder`)
- **Purpose**: Surface unusual transactions via tree-path isolation scores or neural reconstruction MSE.
- **Output**: Anomaly score, threshold, and per-feature deviation/reconstruction error breakdown.
- **Ethical Note**: Statistical anomalies are flagged for analyst review and are **never** automatically labeled as fraud.

## 5. PyTorch Tabular Deep Learning (`TabularMLP`, `TabularTabNet`)
- **TabularMLP**: Configurable hidden layers, `BatchNorm1d`, `ReLU`, `Dropout`, Adam/AdamW/SGD, early stopping on validation loss, `.pt` checkpointing.
- **TabularTabNet**: Native PyTorch sequential attention (Arik & Pfister, 2021) with `GhostBatchNorm`, `GLUBlock`, `Sparsemax` attention masks, and sparsity regularization.
- **Benchmarking Policy**: Evaluated side-by-side against XGBoost and Random Forest on identical splits; tabular tree models may outperform neural networks on smaller datasets and results are reported verbatim.

