# Production environment guide

## Configuration audit (2026-12-24)

- `render.yaml` and `frontend/vercel.json` syntax checks passed. The Blueprint defines a new managed Postgres database, generated JWT secret, server-side provider secrets, explicit CORS setting, upload disk, health check and migration pre-deploy hook. No production endpoint was contacted.
- Production DB startup and migration execution were not tested. The API image starts Uvicorn as a non-root user; migrations are configured as a separate Render pre-deploy command. No migration was applied during this audit.
- Keep `TEST_DATABASE_URL` out of production. The test harness refuses to run without a dedicated test URL and rejects matching application/test database identities.

## Render API environment

Set these in Render's private environment settings or through `render.yaml`:

| Variable | Production value |
| --- | --- |
| `DATABASE_URL` | Render-managed PostgreSQL connection string supplied by the Blueprint |
| `JWT_SECRET_KEY` | Render-generated high-entropy value; do not copy the local secret |
| `CORS_ORIGINS` | Exact Vercel HTTPS origin, for example `https://jobshield.example.vercel.app`; no wildcard |
| `UPLOAD_DIR` | `/var/data/uploads`, backed by the configured Render disk |
| `LLM_PROVIDER` | `gemini` |
| `GEMINI_MODEL` | `gemini-3.1-flash-lite` |
| `GEMINI_API_KEY` | Private Render secret |
| `TAVILY_API_KEY` | Private Render secret for public research |
| `OPENAI_API_KEY` | Optional private secret; live inference previously returned HTTP 429 |
| `LLM_MODEL` | `gpt-4o-mini` |
| `MAX_UPLOAD_MB` | `10` |
| `INVESTIGATION_TIMEOUT_SECONDS` | `90` |
| `INVESTIGATION_REQUESTS_PER_MINUTE` | `5` |

Do not define `TEST_DATABASE_URL` in production. `VITE_API_URL` belongs only in Vercel and must contain the public API base URL ending in `/api`. Vite embeds prefixed variables in client assets; never prefix provider credentials with `VITE_`.

## Local verification status (2026-12-24)

The current isolated verification passed 76 backend tests, 16 frontend tests, Python compile checks and the production frontend build. Real Gemini/Tavily investigations used only the dedicated test database. One Gemini call returned a provider error and Oracle career pages were not fully extractable by the server fetcher; these results do not certify production provider quota or all-provider availability. Browser layout, live production DB, and deployment startup were not verified.

The Blueprint applies `alembic upgrade head` in the pre-deploy step to its new managed database. Confirm the migration target in Render before the first deploy. Never run this against the local application database as part of deployment.

## Security checks

- API authentication remains required for account and investigation routes. Passwords use the existing password hashing helper and JWT signing uses `JWT_SECRET_KEY`.
- CORS configuration rejects `*` and requires explicit origins.
- Upload routes enforce size limits, allowed extensions, document signatures and bounded PDF/DOCX extraction. Tesseract is included in the API image.
- Public URL fetching validates DNS results, blocks private/reserved IPs, pins outbound connections, restricts ports and bounds redirects/response size.
- Provider keys remain server-side. API capability responses expose status only.
- Render's generated database user is dedicated to the production database. Do not provision the app with the local Docker superuser or a shared test role.
- Keep `.env`, private backups and deployment tokens out of Git. The local backup folder is ignored.

## Deployment validation

After both providers finish deployment, set the exact frontend origin in Render CORS and trigger the API deploy. Verify API health, HTTPS, browser registration/login, authenticated dashboard loading and a safe investigation/report flow. Provider model inference should be checked from the authenticated Settings page; configured keys alone do not establish successful inference.

No provider account or deployment authorization was available during this run, so the deployment and public URL remain pending.
