-- NexusOps Enterprise Decision Intelligence Platform
-- Production PostgreSQL Schema (Supabase Compatible)
-- 18 Normalized Tables with Multi-Tenant Organization Isolation

CREATE EXTENSION IF NOT EXISTS "pgcrypto";

-- 1. Organizations
CREATE TABLE IF NOT EXISTS organizations (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    name VARCHAR(160) NOT NULL,
    slug VARCHAR(120) NOT NULL UNIQUE,
    industry VARCHAR(120) DEFAULT 'Enterprise Analytics',
    currency VARCHAR(12) NOT NULL DEFAULT 'INR',
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 2. Users
CREATE TABLE IF NOT EXISTS users (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    auth_provider_id VARCHAR(128),
    organization_id UUID NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
    email VARCHAR(255) NOT NULL UNIQUE,
    password_hash VARCHAR(255),
    full_name VARCHAR(160) NOT NULL,
    role VARCHAR(40) NOT NULL DEFAULT 'administrator'
        CHECK (role IN ('administrator', 'data_analyst', 'data_scientist', 'business_manager', 'executive_viewer')),
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    onboarded BOOLEAN NOT NULL DEFAULT FALSE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_users_org ON users(organization_id);

-- 3. Workspaces
CREATE TABLE IF NOT EXISTS workspaces (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    organization_id UUID NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
    name VARCHAR(160) NOT NULL,
    description TEXT,
    is_default BOOLEAN NOT NULL DEFAULT FALSE,
    created_by UUID REFERENCES users(id) ON DELETE SET NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_workspaces_org ON workspaces(organization_id);

-- 4. Datasets
CREATE TABLE IF NOT EXISTS datasets (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    organization_id UUID NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
    workspace_id UUID NOT NULL REFERENCES workspaces(id) ON DELETE CASCADE,
    name VARCHAR(200) NOT NULL,
    source_type VARCHAR(40) NOT NULL DEFAULT 'upload'
        CHECK (source_type IN ('upload', 'olist_etl', 'demo_synthetic')),
    dataset_domain VARCHAR(64) NOT NULL DEFAULT 'custom',
    version INTEGER NOT NULL DEFAULT 1,
    parent_dataset_id UUID REFERENCES datasets(id) ON DELETE SET NULL,
    raw_storage_path TEXT NOT NULL,
    cleaned_storage_path TEXT,
    row_count INTEGER NOT NULL DEFAULT 0,
    column_count INTEGER NOT NULL DEFAULT 0,
    file_size_bytes BIGINT NOT NULL DEFAULT 0,
    quality_score DOUBLE PRECISION,
    status VARCHAR(40) NOT NULL DEFAULT 'profiled',
    capabilities_json JSONB DEFAULT '{}'::jsonb,
    created_by UUID REFERENCES users(id) ON DELETE SET NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_datasets_org_ws ON datasets(organization_id, workspace_id, created_at DESC);

-- 5. Dataset Columns
CREATE TABLE IF NOT EXISTS dataset_columns (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    dataset_id UUID NOT NULL REFERENCES datasets(id) ON DELETE CASCADE,
    column_name VARCHAR(200) NOT NULL,
    inferred_dtype VARCHAR(40) NOT NULL,
    semantic_role VARCHAR(64) NOT NULL DEFAULT 'feature',
    null_count INTEGER NOT NULL DEFAULT 0,
    null_pct DOUBLE PRECISION NOT NULL DEFAULT 0.0,
    unique_count INTEGER NOT NULL DEFAULT 0,
    stats_json JSONB DEFAULT '{}'::jsonb
);
CREATE INDEX IF NOT EXISTS idx_dataset_columns_ds ON dataset_columns(dataset_id);

-- 6. Data Quality Reports
CREATE TABLE IF NOT EXISTS data_quality_reports (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    dataset_id UUID NOT NULL REFERENCES datasets(id) ON DELETE CASCADE,
    organization_id UUID NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
    stage VARCHAR(32) NOT NULL CHECK (stage IN ('before_cleaning', 'after_cleaning')),
    total_records INTEGER NOT NULL,
    total_columns INTEGER NOT NULL,
    missing_cells INTEGER NOT NULL DEFAULT 0,
    duplicate_rows INTEGER NOT NULL DEFAULT 0,
    outlier_count INTEGER NOT NULL DEFAULT 0,
    invalid_records INTEGER NOT NULL DEFAULT 0,
    quality_score DOUBLE PRECISION NOT NULL,
    operations_json JSONB DEFAULT '[]'::jsonb,
    summary_json JSONB DEFAULT '{}'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_dqr_dataset ON data_quality_reports(dataset_id, created_at DESC);

-- 7. Processing Jobs
CREATE TABLE IF NOT EXISTS processing_jobs (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    organization_id UUID NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
    workspace_id UUID NOT NULL REFERENCES workspaces(id) ON DELETE CASCADE,
    dataset_id UUID REFERENCES datasets(id) ON DELETE SET NULL,
    job_type VARCHAR(64) NOT NULL,
    status VARCHAR(32) NOT NULL DEFAULT 'queued'
        CHECK (status IN ('queued', 'running', 'completed', 'failed')),
    progress_pct INTEGER NOT NULL DEFAULT 0,
    params_json JSONB DEFAULT '{}'::jsonb,
    result_summary_json JSONB DEFAULT '{}'::jsonb,
    error_message TEXT,
    started_at TIMESTAMPTZ,
    completed_at TIMESTAMPTZ,
    created_by UUID REFERENCES users(id) ON DELETE SET NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_jobs_org_status ON processing_jobs(organization_id, status, created_at DESC);

-- 8. Model Experiments
CREATE TABLE IF NOT EXISTS model_experiments (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    organization_id UUID NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
    workspace_id UUID NOT NULL REFERENCES workspaces(id) ON DELETE CASCADE,
    dataset_id UUID NOT NULL REFERENCES datasets(id) ON DELETE CASCADE,
    mlflow_experiment_id VARCHAR(128),
    mlflow_run_id VARCHAR(128),
    name VARCHAR(200) NOT NULL,
    paradigm VARCHAR(16) NOT NULL CHECK (paradigm IN ('ml', 'dl')),
    task_type VARCHAR(48) NOT NULL,
    algorithm VARCHAR(64) NOT NULL,
    target_column VARCHAR(128),
    feature_columns_json JSONB DEFAULT '[]'::jsonb,
    hyperparams_json JSONB DEFAULT '{}'::jsonb,
    random_seed INTEGER NOT NULL DEFAULT 42,
    status VARCHAR(32) NOT NULL DEFAULT 'completed',
    training_duration_sec DOUBLE PRECISION DEFAULT 0.0,
    created_by UUID REFERENCES users(id) ON DELETE SET NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_experiments_org ON model_experiments(organization_id, created_at DESC);

-- 9. Model Versions
CREATE TABLE IF NOT EXISTS model_versions (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    experiment_id UUID NOT NULL REFERENCES model_experiments(id) ON DELETE CASCADE,
    organization_id UUID NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
    version_number INTEGER NOT NULL DEFAULT 1,
    artifact_path TEXT NOT NULL,
    preprocessor_path TEXT,
    framework VARCHAR(32) NOT NULL,
    stage VARCHAR(32) NOT NULL DEFAULT 'staging'
        CHECK (stage IN ('staging', 'production', 'archived')),
    inference_latency_ms DOUBLE PRECISION DEFAULT 0.0,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_model_versions_org ON model_versions(organization_id, created_at DESC);

-- 10. Model Metrics
CREATE TABLE IF NOT EXISTS model_metrics (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    model_version_id UUID NOT NULL REFERENCES model_versions(id) ON DELETE CASCADE,
    split VARCHAR(32) NOT NULL,
    metric_name VARCHAR(64) NOT NULL,
    metric_value DOUBLE PRECISION NOT NULL,
    details_json JSONB DEFAULT '{}'::jsonb
);
CREATE INDEX IF NOT EXISTS idx_model_metrics_mv ON model_metrics(model_version_id);

-- 11. Prediction Jobs
CREATE TABLE IF NOT EXISTS prediction_jobs (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    organization_id UUID NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
    model_version_id UUID NOT NULL REFERENCES model_versions(id) ON DELETE CASCADE,
    dataset_id UUID REFERENCES datasets(id) ON DELETE SET NULL,
    row_count INTEGER NOT NULL DEFAULT 0,
    status VARCHAR(32) NOT NULL DEFAULT 'completed',
    created_by UUID REFERENCES users(id) ON DELETE SET NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_pred_jobs_org ON prediction_jobs(organization_id, created_at DESC);

-- 12. Prediction Results
CREATE TABLE IF NOT EXISTS prediction_results (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    prediction_job_id UUID NOT NULL REFERENCES prediction_jobs(id) ON DELETE CASCADE,
    entity_id VARCHAR(160),
    predicted_value DOUBLE PRECISION,
    predicted_label VARCHAR(80),
    probability DOUBLE PRECISION,
    risk_tier VARCHAR(40),
    shap_values_json JSONB DEFAULT '{}'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_pred_results_job ON prediction_results(prediction_job_id);

-- 13. Customer Segments
CREATE TABLE IF NOT EXISTS customer_segments (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    organization_id UUID NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
    dataset_id UUID NOT NULL REFERENCES datasets(id) ON DELETE CASCADE,
    experiment_id UUID NOT NULL REFERENCES model_experiments(id) ON DELETE CASCADE,
    customer_key VARCHAR(160) NOT NULL,
    cluster_id INTEGER NOT NULL,
    segment_label VARCHAR(80) NOT NULL,
    total_spend DOUBLE PRECISION NOT NULL DEFAULT 0.0,
    order_count INTEGER NOT NULL DEFAULT 0,
    avg_order_value DOUBLE PRECISION NOT NULL DEFAULT 0.0,
    estimated_profit DOUBLE PRECISION NOT NULL DEFAULT 0.0,
    pca_x DOUBLE PRECISION NOT NULL DEFAULT 0.0,
    pca_y DOUBLE PRECISION NOT NULL DEFAULT 0.0
);
CREATE INDEX IF NOT EXISTS idx_customer_segments_exp ON customer_segments(experiment_id);

-- 14. Anomaly Results
CREATE TABLE IF NOT EXISTS anomaly_results (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    organization_id UUID NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
    dataset_id UUID NOT NULL REFERENCES datasets(id) ON DELETE CASCADE,
    experiment_id UUID NOT NULL REFERENCES model_experiments(id) ON DELETE CASCADE,
    record_ref VARCHAR(160) NOT NULL,
    detector VARCHAR(48) NOT NULL,
    anomaly_score DOUBLE PRECISION NOT NULL,
    threshold DOUBLE PRECISION NOT NULL,
    is_anomaly BOOLEAN NOT NULL DEFAULT FALSE,
    contributing_features_json JSONB DEFAULT '[]'::jsonb,
    explanation_text TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_anomaly_results_exp ON anomaly_results(experiment_id, is_anomaly);

-- 15. Optimization Runs
CREATE TABLE IF NOT EXISTS optimization_runs (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    organization_id UUID NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
    workspace_id UUID NOT NULL REFERENCES workspaces(id) ON DELETE CASCADE,
    dataset_id UUID REFERENCES datasets(id) ON DELETE SET NULL,
    optimization_type VARCHAR(64) NOT NULL,
    constraints_json JSONB DEFAULT '{}'::jsonb,
    current_allocation_json JSONB DEFAULT '{}'::jsonb,
    recommended_allocation_json JSONB DEFAULT '{}'::jsonb,
    objective_value DOUBLE PRECISION NOT NULL DEFAULT 0.0,
    solver_status VARCHAR(48) NOT NULL,
    estimated_impact_json JSONB DEFAULT '{}'::jsonb,
    created_by UUID REFERENCES users(id) ON DELETE SET NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_opt_runs_org ON optimization_runs(organization_id, created_at DESC);

-- 16. Scenario Runs
CREATE TABLE IF NOT EXISTS scenario_runs (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    organization_id UUID NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
    workspace_id UUID NOT NULL REFERENCES workspaces(id) ON DELETE CASCADE,
    dataset_id UUID NOT NULL REFERENCES datasets(id) ON DELETE CASCADE,
    name VARCHAR(200) NOT NULL,
    assumptions_json JSONB DEFAULT '{}'::jsonb,
    baseline_kpis_json JSONB DEFAULT '{}'::jsonb,
    simulated_kpis_json JSONB DEFAULT '{}'::jsonb,
    delta_json JSONB DEFAULT '{}'::jsonb,
    model_version_id UUID REFERENCES model_versions(id) ON DELETE SET NULL,
    created_by UUID REFERENCES users(id) ON DELETE SET NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_scenario_runs_org ON scenario_runs(organization_id, created_at DESC);

-- 17. Business Reports
CREATE TABLE IF NOT EXISTS business_reports (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    organization_id UUID NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
    workspace_id UUID NOT NULL REFERENCES workspaces(id) ON DELETE CASCADE,
    dataset_id UUID REFERENCES datasets(id) ON DELETE SET NULL,
    report_type VARCHAR(64) NOT NULL,
    title VARCHAR(240) NOT NULL,
    pdf_storage_path TEXT,
    csv_storage_path TEXT,
    metadata_json JSONB DEFAULT '{}'::jsonb,
    created_by UUID REFERENCES users(id) ON DELETE SET NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_reports_org ON business_reports(organization_id, created_at DESC);

-- 18. Audit Logs
CREATE TABLE IF NOT EXISTS audit_logs (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    organization_id UUID NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
    user_id UUID REFERENCES users(id) ON DELETE SET NULL,
    action VARCHAR(100) NOT NULL,
    resource_type VARCHAR(64) NOT NULL,
    resource_id VARCHAR(128),
    details_json JSONB DEFAULT '{}'::jsonb,
    ip_address VARCHAR(64),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_audit_logs_org ON audit_logs(organization_id, created_at DESC);

