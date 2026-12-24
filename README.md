# JobShield AI

JobShield AI is a recruitment safety workspace for recording job, company, recruiter and offer information and investigating it with source linked checks. Reports are screening assistance; they do not establish that a person, company or offer is authentic.

## Features

- LangGraph supervisor and input selected parallel specialists, with PostgreSQL backed agent status, evidence and risk reports.
- Explainable findings, confidence and evidence coverage, safety recommendations and explicit verification limits.
- Optional OpenAI or Gemini structured analysis and Tavily public research. Without keys, rule based checks still run and provider backed checks report unavailable.
- Currency aware extraction including Indian Rupee values, job fields, payment indicators and recruitment emails.
- PDF, DOCX and image text extraction. Scanned PDF and image OCR require the Tesseract executable.
- Public URL analysis with DNS validation, pinned public IP connections, bounded redirects, timeouts and a 2 MB page response limit.
- User scoped PDF and JSON reports, report polling, history, dashboard risk summaries and safety alert feed.
- Persistent resume and career assessments with text extraction, skill matching, learning roadmap, and interview practice prompts.
- Persistent high/critical alerts with unread/read and resolve actions.
- Five persisted themes: Midnight Burgundy, Forest Green, Natural Sunshine, Premium Rose and Deep Ocean.

## Technology

- React, Vite, Tailwind CSS, React Router, Axios, Lucide, Recharts
- FastAPI, Pydantic, SQLAlchemy 2, Alembic, JWT and Argon2
- PostgreSQL, LangGraph, PyMuPDF, Pillow, pytesseract, python-docx and ReportLab

## Run locally

Follow [INSTALLATION_GUIDE.md](INSTALLATION_GUIDE.md). The API is `http://localhost:8000`, Swagger is `http://localhost:8000/docs`, and Vite serves the app at `http://localhost:5173`.

Set a private `JWT_SECRET_KEY` in `backend/.env`. Provider keys stay on the backend. `LLM_PROVIDER=none` runs without AI keys. Run `alembic upgrade head` after configuring PostgreSQL; schema revisions 0004 and 0005 add career assessments and persistent safety alerts.

## Important API routes

- Auth: `/api/auth/register`, `/api/auth/login`, `/api/auth/me`
- Intake: `/api/scanner/text`, `/api/scanner/url`, `/api/scanner/upload`
- Investigations: `POST /api/investigations/verification/{verification_id}`, `GET /api/investigations`, `GET /api/investigations/{id}`
- Report exports: `GET /api/investigations/{id}/download` (JSON), `GET /api/investigations/{id}/download/pdf` (PDF)
- Alerts: `GET /api/investigations/alerts/current`
- Alert actions: `POST /api/investigations/alerts/{id}/read`, `POST /api/investigations/alerts/{id}/resolve`
- Career coach: `POST /api/career/analyze`, `GET /api/career`
- Dashboard and history: `/api/dashboard/*`, `/api/verifications`
- Provider readiness and live checks: `GET /api/system/capabilities`, `POST /api/system/capabilities/verify`

## Tests

Backend tests need a dedicated disposable PostgreSQL database set with `TEST_DATABASE_URL`; see [INSTALLATION_GUIDE.md](INSTALLATION_GUIDE.md). Frontend checks are `npm test` and `npm run build` from `frontend`.

The backend test harness now stops before app imports if `TEST_DATABASE_URL` is absent or matches the configured application database. Latest results on 2026-12-24: backend **84 passed, 0 skipped** on the isolated test database; frontend **16 passed across 8 files**; Python compilation and production build passed. Four official Amazon/Oracle listings completed the real API and agent workflow; all four submitted job IDs were exact-match confirmed, and the final Gemini analyses succeeded. The Oracle requisition API fallback retrieved full public listing content through the SSRF-protected fetch path. Browser visual inspection remains unverified because browser automation could not initialize. See [REAL_WORLD_JD_TEST_REPORT.md](REAL_WORLD_JD_TEST_REPORT.md), [TEST_REPORT.md](TEST_REPORT.md), and [FINAL_COMPLETION_REPORT.md](FINAL_COMPLETION_REPORT.md).

## Local startup

In PowerShell, use two terminals from the project root:

```powershell
cd backend
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload
```

```powershell
cd frontend
npm run dev
```

Configure the backend `.env` with a local `DATABASE_URL`, `JWT_SECRET_KEY`, and any provider keys needed for AI/research. Do not point `TEST_DATABASE_URL` at user data; tests can recreate their dedicated test schema.

## Architecture and limits

See [ARCHITECTURE_DOCUMENTATION.md](ARCHITECTURE_DOCUMENTATION.md), [AGENT_WORKFLOW_DOCUMENTATION.md](AGENT_WORKFLOW_DOCUMENTATION.md), [API_CONFIGURATION_GUIDE.md](API_CONFIGURATION_GUIDE.md), [TEST_REPORT.md](TEST_REPORT.md), and [FINAL_COMPLETION_REPORT.md](FINAL_COMPLETION_REPORT.md). Investigation tasks use in-process FastAPI background tasks, and the rate limiter is per API process. In-flight work is not durable across server restart.

## Latest UI and assessment corrections

The investigation heading wraps complete company, position and salary values; evidence uses safe Markdown rendering and visibly separates source type, verification status, quoted text and collecting agent. Career review history is displayed from persisted account records, and job requirement comparison is clearly limited when no job description is available. See `TEST_REPORT.md` for the latest verification and limitations.

## Deployment preparation

The Render API/database Blueprint and Vercel SPA configuration are prepared in `render.yaml`, `backend/Dockerfile`, and `frontend/vercel.json`. No public deployment has been created because this workspace has no Git remote or deployment credentials. See [DEPLOYMENT_GUIDE.md](DEPLOYMENT_GUIDE.md) and [PRODUCTION_ENVIRONMENT_GUIDE.md](PRODUCTION_ENVIRONMENT_GUIDE.md). The local application database safety audit and backup details are in [DATABASE_SAFETY_AUDIT.md](DATABASE_SAFETY_AUDIT.md).
