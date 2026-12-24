# Deployment guide

## Free-tier layout

The current Blueprint in `render.yaml` creates one Render Free Docker web service for the FastAPI backend. It does not create a Render database or attach a disk. PostgreSQL is supplied by the existing Neon project through environment variables configured in the Render dashboard. The frontend remains a Vercel static Vite deployment using `frontend/vercel.json`.

The Blueprint currently selects Render's Singapore region. Confirm the Neon project's region and align the Render service region where available to reduce cross-region latency; Neon details were not accessed during this preparation.

No provider account was accessed and nothing was deployed as part of this local preparation.

## Render environment configuration

After connecting the repository to Render and syncing the Blueprint, set these values in the backend service's Environment page. Do not put database credentials or provider API keys in this repository.

| Variable | Configuration |
| --- | --- |
| `DATABASE_URL` | Copy the **pooled** Neon connection string. Its hostname includes `-pooler`; keep `sslmode=require` and any Neon-provided channel-binding setting. The app's SQLAlchemy URL normalizer preserves query parameters and enforces `sslmode=require` for Neon hosts. |
| `MIGRATION_DATABASE_URL` | Copy the **direct, non-pooled** Neon connection string for the same database. Keep `sslmode=require`. The startup migration command requires this variable when `RUN_MIGRATIONS=true`. |
| `JWT_SECRET_KEY` | Render generates this value from the Blueprint. Keep it private. |
| `GEMINI_API_KEY` | Add the Gemini key through Render's secret environment settings if Gemini inference is wanted. |
| `TAVILY_API_KEY` | Add the Tavily key through Render's secret environment settings if web research is wanted. |
| `OPENAI_API_KEY` | Optional. |
| `CORS_ORIGINS` | Set the exact Vercel HTTPS origin, for example `https://your-app.vercel.app`; do not include `*`. |

`RUN_MIGRATIONS=true` and `UPLOAD_DIR=/tmp/jobshield-uploads` are set by the Blueprint. `MAX_UPLOAD_MB`, provider selection, model name, and investigation limits also have non-secret Blueprint values. No actual Neon URL is stored in the YAML.

Neon documents pooled endpoints as the default choice for web applications, with `-pooler` in the hostname. It requires TLS; its connection strings use `sslmode=require`. The app avoids creating a second SQLAlchemy client pool when the pooled endpoint is detected. For migrations, use the direct endpoint because Neon’s transaction-mode pooler is not intended for schema migration sessions. [Neon pooling](https://neon.com/docs/connect/connection-pooling) · [Neon TLS](https://neon.com/docs/connect/connect-securely)

## Alembic startup behavior

Render Free does not provide the paid pre-deploy command hook. The Docker entrypoint therefore runs `alembic upgrade head` before Uvicorn starts when `RUN_MIGRATIONS=true`. It uses `MIGRATION_DATABASE_URL` for this command and fails startup if that direct URL is missing. Uvicorn then starts with the pooled `DATABASE_URL` and Render's `PORT` value.

The migrations were reviewed as a forward chain from `0001_phase1_foundation` through `0005_safety_alerts`. Upgrades create tables/indexes and add columns; the `drop_*` operations are in downgrade functions and are not run by `alembic upgrade head`. Offline SQL for the full chain was generated and inspected, and `alembic upgrade head` against the dedicated isolated test database reported `0005_safety_alerts (head)`. That test database was already at head, so this run did not apply the full DDL to a fresh database. No local application database or Neon database was connected to, modified, or migrated during preparation. Before first deployment, confirm the Neon database is empty or intentionally dedicated to JobShieldAI.

Migrations run on every container start, but `upgrade head` is repeatable after the database reaches the current revision. Render Free runs one instance; do not scale this setup to concurrent instances without moving migrations to a single-run deployment mechanism.

## Upload and filesystem limits

Render Free has an **ephemeral filesystem**. The configured `/tmp/jobshield-uploads` directory is temporary and may be cleared on deploy, restart, or spin-down. Uploaded PDF/DOCX files are not durably retained. Extracted submission text and other database-backed metadata can remain in Neon, but the original file may disappear. Do not promise permanent file storage or use this tier for workflows that require later access to original documents. Durable uploads require an external object-storage integration, which this project does not currently implement.

Free services can spin down after inactivity and take time to wake. They may restart, have limited monthly runtime, and cannot attach persistent disks. Investigation work uses FastAPI in-process background tasks and is not durable across restarts. These limits make the free tier suitable for a preview or hobby deployment, not a reliability guarantee.

## Frontend on Vercel

Preserve the existing frontend configuration:

1. Create a Vercel project with root directory `frontend`.
2. Build with `npm run build` and publish `dist`.
3. Set `VITE_API_URL` to `https://<render-service-host>/api` in Vercel's environment settings.
4. Set the Render `CORS_ORIGINS` value to the resulting Vercel HTTPS origin, then redeploy the API.

The Vite environment variable is public browser configuration and must not contain credentials. `frontend/vercel.json` retains the SPA rewrite.

## First-deploy checklist

1. Create or select an empty Neon database and copy both pooled and direct connection URLs from its Connect dialog. Never paste either URL into Git or chat.
2. Connect the repository to Render and sync the Blueprint. Confirm it creates only the `jobshield-api` Free web service.
3. Add the pooled Neon URL as `DATABASE_URL` and the direct Neon URL as `MIGRATION_DATABASE_URL` in Render's Environment page. Keep Neon TLS parameters intact.
4. Add/confirm `JWT_SECRET_KEY`, Gemini/Tavily keys if used, and `CORS_ORIGINS` in Render. Verify the secret values are stored only in the provider dashboard.
5. Create the Vercel project using the steps above and set `VITE_API_URL`.
6. Deploy manually from the provider dashboard. Check Render logs for Alembic reaching head and Uvicorn binding to `PORT`; then check `/api/health` and test registration, login, a text investigation, JSON/PDF report retrieval, and alert/career routes.
7. Treat uploaded originals as temporary until object storage is implemented.

No deployment, Neon connection, migration, GitHub push, or provider resource creation was performed during this preparation.

## Local validation performed

- `render.yaml` parsed successfully and contains one Free Docker web service, no Render database resource, and no disk configuration.
- The backend Docker image built locally. A temporary container started with `RUN_MIGRATIONS=false` and dummy database settings; `GET /openapi.json` returned HTTP 200 on the configured `PORT`. No database-backed endpoint was called. A separate container check confirmed startup fails closed when migrations are enabled but `MIGRATION_DATABASE_URL` is missing.
- Backend tests: **88 passed, 0 skipped** using only the dedicated isolated test database. Python compileall passed.
- `alembic upgrade head` against the isolated test database reported `0005_safety_alerts (head)`; that test DB was already current. Offline SQL generation covered the full base-to-head chain and showed table creation/additive columns with no destructive statements in the upgrade path. No connection was made to the local application database or Neon.
- Neon URL unit tests cover psycopg driver normalization, automatic TLS requirement, preserving `verify-full`, and avoiding a second client pool for a Neon `-pooler` host.

These checks do not prove a live Neon connection or a Render deployment. Those require the Neon URLs and provider configuration to be entered privately in the Render dashboard.
