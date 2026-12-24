# Windows 10/11 installation guide

## 1. Install prerequisites

Install Python 3.11 or newer, Node.js 20 LTS or newer, and Docker Desktop (or use a local PostgreSQL service). Image OCR also needs the Tesseract executable. Open PowerShell in the `JobShieldAI` project folder.

## 2. Start PostgreSQL

```powershell
docker compose up -d postgres
docker compose ps
```

The local database is `jobshield` with user `jobshield`. The default password is for local development only. To change it before first start, set `$env:POSTGRES_PASSWORD` then run `docker compose up -d postgres`.

## 3. Configure and start the backend

```powershell
cd backend
py -3 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
Copy-Item .env.example .env
```

Edit `backend\.env` and set a private `JWT_SECRET_KEY`. A secret can be generated in PowerShell:

```powershell
python -c "import secrets; print(secrets.token_urlsafe(48))"
```

Apply the database migration and run the API:

```powershell
alembic upgrade head
uvicorn app.main:app --reload
```

Keep this terminal running. API docs are at http://localhost:8000/docs.

## 4. Start the frontend

Open another PowerShell window in the project folder:

```powershell
cd frontend
npm install
npm run dev
```

Open http://localhost:5173, create an account, then submit content. The API is at http://localhost:8000.

## 5. Configure optional investigation providers

Edit `backend\.env` to choose `LLM_PROVIDER=none`, `openai`, or `gemini`. Set the corresponding server-side API key for OpenAI or Gemini. `TAVILY_API_KEY` enables attributed public web research. For Gemini, set `GEMINI_MODEL` to a currently supported generateContent model. After startup, open Settings and run a live check; a configured key is not considered verified until an actual request succeeds. The default `none` mode runs deterministic checks without an LLM key. See [API_CONFIGURATION_GUIDE.md](API_CONFIGURATION_GUIDE.md).

The app starts investigations after submission and provides a report page, execution status, evidence, recommendations, extracted fields, and PDF/JSON downloads. Submissions and reports are scoped to the signed-in account. A report is a screening aid, not proof of identity or authenticity.

## 6. Run tests

Use a dedicated PostgreSQL database for tests. Create it once (the example uses the same local credentials):

```powershell
docker compose exec postgres createdb -U jobshield jobshield_test
```

In a backend PowerShell window with `.venv` active:

```powershell
$env:TEST_DATABASE_URL = "postgresql+psycopg://jobshield:change-this-local-password@localhost:5432/jobshield_test"
$env:JWT_SECRET_KEY = "a-test-only-secret-with-more-than-32-characters"
$env:LLM_PROVIDER = "none"
$env:TAVILY_API_KEY = ""
python -m pytest -q
```

The test fixture creates and drops tables in the database named by `TEST_DATABASE_URL`. Never point it at a database containing application data. The test suite fails before importing application modules when this variable is missing or when its host/port/database matches the configured application database; it never falls back to the application database.

In a frontend terminal:

```powershell
npm test
npm run build
```

## Troubleshooting

- If port 5432 is occupied, change the host port in `docker-compose.yml` and update `DATABASE_URL` and `TEST_DATABASE_URL` accordingly.
- If PowerShell blocks venv activation, use `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned` and reopen PowerShell.
- If `/api/health` reports database unavailable, confirm the container is healthy with `docker compose ps` and verify the backend `.env` URL.
- PDF selectable text and DOCX content are extracted by the backend. Scanned-PDF and image OCR use Tesseract; the backend checks `PATH` and auto-detects the standard `C:\Program Files\Tesseract-OCR` Windows install. For a custom install, set `TESSERACT_CMD` to the executable path. OCR applies per-page and pixel/time limits.
- Public job URL review fetches only validated public text pages, with IP pinning, limited redirects, request timeouts and a 2 MB response cap.
- Investigation reports can be downloaded in PDF or JSON format from the report page.
- Investigation tasks use in-process API background tasks; a server restart can interrupt them. Current rate limits are per server process.
- See [ARCHITECTURE_DOCUMENTATION.md](ARCHITECTURE_DOCUMENTATION.md) and [AGENT_WORKFLOW_DOCUMENTATION.md](AGENT_WORKFLOW_DOCUMENTATION.md) for evidence, risk-score, career and external-provider limits.

## Test database safety

Before running backend tests, set `TEST_DATABASE_URL` to a disposable PostgreSQL database created specifically for tests. The backend test fixture creates and drops tables in that database. Do not point it at the development or production database. The latest project test pass used `jobshield_test_codex_bd543940b8` and did not run Alembic or reset the configured application database.

A previous check reported 34 backend tests; this is superseded by the final 37-test run recorded below. Browser visual checks at the requested desktop, tablet and mobile viewport sizes were unavailable in that run; use the responsive report and career pages at those sizes before release if screenshots or visual sign-off are required.

## Final deployment and isolation notes

`backend/tests/conftest.py` requires a distinct `TEST_DATABASE_URL` before test collection. It validates host/port/database identity before importing application modules and never falls back to the app database. The worker also refuses test-time execution if isolation is not verified.

Latest comprehensive checks (2026-12-24): backend **73 passed, 0 skipped** with dedicated test DB `jobshield_test_codex_bd543940b8`; missing-URL collection and application-identical URL checks both failed closed as expected; frontend **16 passed in 8 files**; Python compile and production build passed. For production setup, see [DEPLOYMENT_GUIDE.md](DEPLOYMENT_GUIDE.md) and [PRODUCTION_ENVIRONMENT_GUIDE.md](PRODUCTION_ENVIRONMENT_GUIDE.md). A pre-deployment local database backup is in the ignored `private-backups/` directory and must be kept private.
