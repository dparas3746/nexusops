# NexusOps — Enterprise Architecture & Diagrams

## 1. System Architecture Diagram

```mermaid
flowchart TB
    subgraph Frontend["Next.js App Router (Vercel)"]
        Pages["18 Enterprise Modules (Dashboard, Data, Quality, EDA, BI, ML Lab, DL Lab, XAI, OR-Tools, Simulator, Reports, Registry, Settings)"]
        Context["AppContext (JWT / Supabase Auth, Workspace & Active Dataset)"]
    end

    subgraph Backend["FastAPI REST Platform (Python 3.12 · Docker)"]
        API["Modular API Routers (/api/*) + RBAC + Rate Limiting"]
        DataEng["Data Intelligence Engine (Profiler, Semantic Roles, Cleaner)"]
        BIEng["BI & Exploratory Analytics Engine"]
        MLEng["ML Engine (K-Means, Hierarchical, LogReg, RF, XGBoost, CatBoost, IsoForest)"]
        DLEng["PyTorch DL Engine (TabularMLP, TabNet, DenoisingAutoencoder)"]
        XAIEng["Explainable AI (SHAP Tree/Linear/Kernel)"]
        OptEng["Decision Optimization (Google OR-Tools GLOP/CBC) & Scenario Simulator"]
        RepEng["Executive Reporting (ReportLab PDF + CSV)"]
    end

    subgraph DataLayer["Persistence, Artifacts & MLOps"]
        DB["Supabase PostgreSQL (18 Tables + RLS) / Local SQLite Fallback"]
        Obj["Supabase Storage / Local Object Store (.csv, .joblib, .pt, .pdf)"]
        MLflow["MLflow Experiment Tracking"]
    end

    Pages --> Context --> API
    API --> DataEng & BIEng & MLEng & DLEng & XAIEng & OptEng & RepEng
    DataEng & BIEng & MLEng & DLEng & OptEng & RepEng --> DB
    DataEng & MLEng & DLEng & RepEng --> Obj
    MLEng & DLEng --> MLflow
```

## 2. Entity-Relationship Diagram (PostgreSQL 18-Table Schema)

```mermaid
erDiagram
    organizations ||--o{ users : "contains"
    organizations ||--o{ workspaces : "owns"
    workspaces ||--o{ datasets : "hosts"
    datasets ||--o{ dataset_columns : "profiles"
    datasets ||--o{ data_quality_reports : "audits"
    datasets ||--o{ processing_jobs : "tracks"
    datasets ||--o{ model_experiments : "trains"
    model_experiments ||--o{ model_versions : "versions"
    model_versions ||--o{ model_metrics : "evaluates"
    model_versions ||--o{ prediction_jobs : "serves"
    prediction_jobs ||--o{ prediction_results : "stores"
    datasets ||--o{ customer_segments : "clusters"
    datasets ||--o{ anomaly_results : "flags"
    workspaces ||--o{ optimization_runs : "optimizes"
    workspaces ||--o{ scenario_runs : "simulates"
    workspaces ||--o{ business_reports : "exports"
    organizations ||--o{ audit_logs : "logs"
```

## 3. End-to-End Data Flow

```mermaid
flowchart LR
    Raw["Raw CSV / XLSX / Kaggle Olist"] --> Profile["Semantic Profiling & Quality Scoring (v1_raw.csv preserved)"]
    Profile --> Clean["Configurable Cleaning Pipeline (v2_cleaned.csv)"]
    Clean --> BI["Dynamic KPI & EDA Engine (Zero Hardcoded Metrics)"]
    Clean --> Split["Leakage-Free 70/15/15 Split (Preprocessor Fit on Train Only)"]
    Split --> Train["ML & PyTorch DL Training + MLflow Tracking"]
    Train --> SHAP["Global & Local SHAP Attribution"]
    Train --> OR["OR-Tools Constrained Optimization & What-If Simulator"]
    OR --> PDF["ReportLab PDF & CSV Executive Reports"]
```

## 4. Machine Learning & PyTorch Deep Learning Architectures

```mermaid
flowchart TD
    subgraph TabularPrep["Leakage-Free Preprocessing (Train Split Only)"]
        Num["Numeric: Median Imputer -> StandardScaler"]
        Cat["Categorical: Mode Imputer -> OneHotEncoder"]
    end

    subgraph PyTorchDL["PyTorch Neural Architectures"]
        MLP["TabularMLP: Linear -> BatchNorm1d -> ReLU -> Dropout -> Head"]
        TabNet["TabularTabNet: GhostBN -> Sequential GLU FeatureTransformer + Sparsemax AttentiveTransformer -> Feature Masks"]
        DAE["DenoisingAutoencoder: x + N(0, sigma) -> Encoder -> Latent -> Decoder -> Per-Feature MSE"]
    end

    TabularPrep --> MLP & TabNet & DAE
```

