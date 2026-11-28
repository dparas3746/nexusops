-- NexusOps Supabase Row-Level Security (RLS) Policies
-- Enforces strict organization-level tenant isolation

CREATE OR REPLACE FUNCTION public.current_user_org_id()
RETURNS UUID
LANGUAGE sql
STABLE
SECURITY DEFINER
AS $$
    SELECT organization_id FROM public.users
    WHERE auth_provider_id = auth.uid()::text
       OR id = auth.uid()
    LIMIT 1;
$$;

ALTER TABLE organizations ENABLE ROW LEVEL SECURITY;
ALTER TABLE users ENABLE ROW LEVEL SECURITY;
ALTER TABLE workspaces ENABLE ROW LEVEL SECURITY;
ALTER TABLE datasets ENABLE ROW LEVEL SECURITY;
ALTER TABLE dataset_columns ENABLE ROW LEVEL SECURITY;
ALTER TABLE data_quality_reports ENABLE ROW LEVEL SECURITY;
ALTER TABLE processing_jobs ENABLE ROW LEVEL SECURITY;
ALTER TABLE model_experiments ENABLE ROW LEVEL SECURITY;
ALTER TABLE model_versions ENABLE ROW LEVEL SECURITY;
ALTER TABLE model_metrics ENABLE ROW LEVEL SECURITY;
ALTER TABLE prediction_jobs ENABLE ROW LEVEL SECURITY;
ALTER TABLE prediction_results ENABLE ROW LEVEL SECURITY;
ALTER TABLE customer_segments ENABLE ROW LEVEL SECURITY;
ALTER TABLE anomaly_results ENABLE ROW LEVEL SECURITY;
ALTER TABLE optimization_runs ENABLE ROW LEVEL SECURITY;
ALTER TABLE scenario_runs ENABLE ROW LEVEL SECURITY;
ALTER TABLE business_reports ENABLE ROW LEVEL SECURITY;
ALTER TABLE audit_logs ENABLE ROW LEVEL SECURITY;

-- Direct organization_id policies
CREATE POLICY org_isolation_organizations ON organizations
    FOR ALL USING (id = public.current_user_org_id());

CREATE POLICY org_isolation_users ON users
    FOR ALL USING (organization_id = public.current_user_org_id());

CREATE POLICY org_isolation_workspaces ON workspaces
    FOR ALL USING (organization_id = public.current_user_org_id());

CREATE POLICY org_isolation_datasets ON datasets
    FOR ALL USING (organization_id = public.current_user_org_id());

CREATE POLICY org_isolation_dqr ON data_quality_reports
    FOR ALL USING (organization_id = public.current_user_org_id());

CREATE POLICY org_isolation_jobs ON processing_jobs
    FOR ALL USING (organization_id = public.current_user_org_id());

CREATE POLICY org_isolation_experiments ON model_experiments
    FOR ALL USING (organization_id = public.current_user_org_id());

CREATE POLICY org_isolation_model_versions ON model_versions
    FOR ALL USING (organization_id = public.current_user_org_id());

CREATE POLICY org_isolation_prediction_jobs ON prediction_jobs
    FOR ALL USING (organization_id = public.current_user_org_id());

CREATE POLICY org_isolation_customer_segments ON customer_segments
    FOR ALL USING (organization_id = public.current_user_org_id());

CREATE POLICY org_isolation_anomaly_results ON anomaly_results
    FOR ALL USING (organization_id = public.current_user_org_id());

CREATE POLICY org_isolation_optimization_runs ON optimization_runs
    FOR ALL USING (organization_id = public.current_user_org_id());

CREATE POLICY org_isolation_scenario_runs ON scenario_runs
    FOR ALL USING (organization_id = public.current_user_org_id());

CREATE POLICY org_isolation_business_reports ON business_reports
    FOR ALL USING (organization_id = public.current_user_org_id());

CREATE POLICY org_isolation_audit_logs ON audit_logs
    FOR ALL USING (organization_id = public.current_user_org_id());

-- Child table policies joined via parent foreign keys
CREATE POLICY org_isolation_dataset_columns ON dataset_columns
    FOR ALL USING (
        EXISTS (
            SELECT 1 FROM datasets d
            WHERE d.id = dataset_columns.dataset_id
              AND d.organization_id = public.current_user_org_id()
        )
    );

CREATE POLICY org_isolation_model_metrics ON model_metrics
    FOR ALL USING (
        EXISTS (
            SELECT 1 FROM model_versions mv
            WHERE mv.id = model_metrics.model_version_id
              AND mv.organization_id = public.current_user_org_id()
        )
    );

CREATE POLICY org_isolation_prediction_results ON prediction_results
    FOR ALL USING (
        EXISTS (
            SELECT 1 FROM prediction_jobs pj
            WHERE pj.id = prediction_results.prediction_job_id
              AND pj.organization_id = public.current_user_org_id()
        )
    );

