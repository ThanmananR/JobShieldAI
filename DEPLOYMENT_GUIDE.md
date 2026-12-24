# Deployment guide

## Stabilization review (2026-12-24)

- Existing `render.yaml` and `frontend/vercel.json` parse successfully. `render.yaml` points `DATABASE_URL` at a newly provisioned managed database, generates `JWT_SECRET_KEY`, keeps API keys unsynced/private, configures an explicit `CORS_ORIGINS` value, and mounts the upload disk. Vercel rewrites SPA routes to `index.html`.
- The Docker image installs Tesseract and launches Uvicorn as the unprivileged `jobshield` user. `/api/health` checks a database query. Alembic history was inspected through `0005_safety_alerts`; no deployment migration was executed.
- Not verified: cloud service startup, deployed health endpoint, real production DB connection, paid plan settings, browser origin/CORS behavior, and production object storage. No cloud account was accessed and no resources were created.
- Operational gap: investigations use FastAPI in-process background tasks. They can be lost across process restart and do not provide a durable, shared multi-instance queue. Review this limit before scaling or promising delivery guarantees.
- Final local verification on 2026-12-24: backend **76/76**, frontend **16/16**, compile checks and production build passed. Four real career URL E2E submissions ran only on the dedicated test DB; one Gemini result was partial and two Oracle career pages exposed only a short client-rendered shell to server-side fetch. This is not a production deployment verification. Browser checks, cloud startup, and exact Oracle listing extraction remain unverified; see `REAL_WORLD_JD_TEST_REPORT.md`.
- No deployment or Git push was performed. The full code/test audit results are in `TEST_REPORT.md`.

## Prepared architecture

- **Frontend:** Vercel static Vite project. Set the project root to `frontend`, build with `npm run build`, publish `dist`, and use `frontend/vercel.json` so React Router URLs resolve to the SPA entry point.
- **API and database:** Render Blueprint in `render.yaml`: a Docker-based FastAPI service, new managed PostgreSQL database in Singapore, persistent upload disk, HTTPS health check, and Alembic `preDeployCommand`.
- **OCR:** `backend/Dockerfile` installs English Tesseract and runs the API as an unprivileged `jobshield` user after setting upload-directory ownership.

The Render Blueprint selects paid compute/database/storage resources. Review the current plan and billing details in your provider dashboard before syncing it. Render's pre-deploy command is the deployment hook for migrations and is available on paid web services; it is configured to run only against the Blueprint's new managed database. [Render Blueprint specification](https://render.com/docs/blueprint-spec) [Render deploy commands](https://render.com/docs/deploys)

## Deploy steps requiring account access

1. Create or select a private Git repository and push this project through your authorized Git account. This workspace currently has no Git repository or remote.
2. In Render, connect that repository and create a Blueprint from `render.yaml`. Confirm that `jobshield-production` is a newly created database, not an existing resource, and review the paid service/database/disk plans.
3. Supply `GEMINI_API_KEY` and `TAVILY_API_KEY` in Render's secret settings. `OPENAI_API_KEY` is optional; prior OpenAI inference returned HTTP 429. Never place these values in Vercel.
4. Create the Vercel project from the same repository with project root `frontend`. Set `VITE_API_URL` to `https://<render-service-host>/api`. This value is public browser configuration, not a credential. Vercel makes `VITE_` values available to client code at build time. [Vercel Vite deployment](https://vercel.com/docs/frameworks/frontend/vite)
5. Copy the final Vercel HTTPS origin into Render's `CORS_ORIGINS` value exactly, without `*`, and redeploy the API.
6. Verify `https://<render-service-host>/api/health`, then test registration, login, dashboard, a safe text submission/investigation, report JSON/PDF, alerts and Career Coach from the Vercel HTTPS URL.

## Operational constraints

- The current workspace has Docker only; Vercel and Render CLIs and deployment credentials are not available. No deployment or provider resource creation was attempted. There is no public URL yet.
- Render disk-backed uploads require one API instance and can cause a short restart on deploy. Investigation jobs run in-process and are not durable across service restarts. A durable queue and shared object storage are future production hardening if multi-instance scale or lossless in-flight jobs are required.
- Do not point Render at the local `jobshield` database or use `TEST_DATABASE_URL` in production. Render's `DATABASE_URL` is generated from the new managed database.
- The local pre-deployment backup is documented in `DATABASE_SAFETY_AUDIT.md`; it contains application data and is excluded by `.gitignore`. Keep it private and retain an independent encrypted copy before any future migration or cutover.
