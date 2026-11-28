# NexusOps — AI-Powered Enterprise Business Intelligence & Predictive Decision Platform

**Tagline:** *Intelligence Behind Every Business Decision*

NexusOps is an end-to-end, multi-tenant enterprise decision intelligence platform built with **Next.js (App Router, TypeScript, Tailwind CSS)**, **FastAPI (Python 3.12)**, **PostgreSQL / Supabase**, **Scikit-Learn / XGBoost / CatBoost**, **PyTorch (MLP, TabNet, Denoising Autoencoder)**, **SHAP**, **Google OR-Tools**, **MLflow**, and **ReportLab**.

---

## Core Architecture & Modules

- **Enterprise Authentication & Multi-Tenant RBAC**: Organization & workspace isolation, 5 enterprise roles (`administrator`, `data_scientist`, `data_analyst`, `business_manager`, `executive_viewer`), and audit logging.
- **Enterprise Data Intelligence Engine**: CSV/XLSX upload, automatic semantic column detection, data quality scoring (0–100), non-destructive cleaning pipeline, before/after comparison, and Kaggle Olist 8-table ETL (`backend/app/data/olist_etl.py`).
- **Executive BI & Exploratory Analytics**: Live dataset-calculated KPIs (Revenue, Profit, Margin, Orders, AOV, Active Customers, Retention, Historical CLV, Inventory Risk, Revenue Leakage), interactive filters, Pearson correlation matrices, and automated statistical findings.
- **Machine Learning Lab**: K-Means / Hierarchical + PCA segmentation, Churn Risk, CLV Regression, Isolation Forest Anomaly Detection, and Product Profitability Classification with strict 70/15/15 leakage-free splitting and MLflow tracking.
- **PyTorch Deep Learning Lab**: Configurable Tabular MLP, authentic PyTorch TabNet (`GhostBatchNorm` + `Sparsemax` attention masks), and Denoising Autoencoder with early stopping, `.pt` checkpoints, and honest ML-vs-DL comparison.
- **Explainable AI (SHAP)**: Global feature importance and per-record positive/negative prediction reasoning with clear attribution-vs-causality boundaries.
- **OR-Tools Decision Optimization & What-If Simulator**: Constrained LP/MIP solvers for Budget Allocation, Product Profitability, Inventory Reorder, Retention Budget, and Resource Allocation, plus interactive financial & model-backed scenario simulation.
- **Executive Business Reporting**: 8 ReportLab PDF & CSV report generators sourced from live DB and model outputs.

---

## Quick Start (Local Development)

### 1. Backend
```powershell
cd backend
cp .env.example .env
pip install torch --index-url https://download.pytorch.org/whl/cpu
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000
```
API docs: `http://localhost:8000/docs`

### 2. Frontend
```powershell
cd frontend
cp .env.example .env.local
npm install
npm run dev
```
App URL: `http://localhost:3000`

### 3. Automated Tests
```powershell
# Backend suite
cd backend
pytest -v

# Frontend build & Playwright E2E
cd frontend
npm run build
npx playwright test
```

See [docs/architecture.md](docs/architecture.md), [docs/data_dictionary.md](docs/data_dictionary.md), [docs/model_cards.md](docs/model_cards.md), and [docs/deployment.md](docs/deployment.md) for full technical documentation.
