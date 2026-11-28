# NexusOps Deployment Guide (Vercel + Cloud Backend + Supabase)

## 1. Provision Supabase (PostgreSQL, Auth & Storage)
1. Create a Supabase project.
2. In the Supabase SQL Editor, execute:
   - `database/schema.sql` (creates all 18 normalized tables & indexes)
   - `database/rls_policies.sql` (enforces `organization_id` Row-Level Security)
3. In **Storage**, create two **private** buckets:
   - `nexusops-datasets`
   - `nexusops-artifacts`
4. Copy the PostgreSQL connection string (Transaction/Session Pooler), `SUPABASE_URL`, `SUPABASE_SERVICE_ROLE_KEY`, `SUPABASE_ANON_KEY`, and `SUPABASE_JWT_SECRET`.

## 2. Deploy FastAPI Backend (Render / Railway / Fly.io via Docker)
1. Use `backend/Dockerfile` (or `backend/render.yaml`).
2. Configure environment variables (never commit `.env`):
   - `APP_ENV=production`
   - `AUTH_MODE=supabase` (or `local` for self-contained JWT auth)
   - `STORAGE_MODE=supabase`
   - `DATABASE_URL=postgresql+psycopg2://...`
   - `SUPABASE_URL`, `SUPABASE_SERVICE_ROLE_KEY`, `SUPABASE_JWT_SECRET`
   - `ALLOWED_ORIGINS=https://your-vercel-domain.vercel.app`
   - `MAX_UPLOAD_MB=50`
3. Verify `/health` returns `{"status": "ok"}`.

## 3. Deploy Next.js Frontend (Vercel)
1. Connect the GitHub repository and set **Root Directory** to `frontend`.
2. Set Environment Variables in Vercel:
   - `NEXT_PUBLIC_API_URL=https://your-backend-host.onrender.com`
   - `NEXT_PUBLIC_AUTH_MODE=local` (or `supabase`)
   - `NEXT_PUBLIC_SUPABASE_URL` & `NEXT_PUBLIC_SUPABASE_ANON_KEY` (if using Supabase Auth client)
3. Deploy and verify end-to-end login, demo dataset loading, KPI calculation, ML/DL training, SHAP, OR-Tools optimization, and PDF report export.

