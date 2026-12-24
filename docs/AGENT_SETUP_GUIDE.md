# Agent setup guide

## Requirements

- Python 3.11 or newer (LangGraph currently requires Python 3.11+)
- Node.js 20 or newer
- PostgreSQL 16 or a compatible PostgreSQL service
- Tesseract OCR executable if image OCR is needed
- python-docx and ReportLab are installed from requirements for DOCX intake and PDF report export

## Backend setup on Windows

From the repository root in PowerShell:

```powershell
cd backend
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
Copy-Item .env.example .env
```

Edit `backend/.env`: set a random `JWT_SECRET_KEY` of at least 32 characters and set the PostgreSQL `DATABASE_URL`. Apply migrations and start the API:

```powershell
alembic upgrade head
uvicorn app.main:app --reload
```

## Provider configuration

| Variable | Meaning |
| --- | --- |
| `LLM_PROVIDER` | `none` (default), `openai`, or `gemini` |
| `LLM_MODEL` | Model identifier for the selected LLM provider |
| `OPENAI_API_KEY` | Required when provider is `openai` |
| `GEMINI_API_KEY` | Required when provider is `gemini` |
| `TAVILY_API_KEY` | Enables public web research |
| `INVESTIGATION_TIMEOUT_SECONDS` | End-to-end graph timeout |
| `INVESTIGATION_REQUESTS_PER_MINUTE` | Per-process per-user start limit |

No AI key is required for `LLM_PROVIDER=none`. Rule-based checks still run; provider-backed research is marked unavailable if no Tavily key is set. Provider secrets belong only in backend `.env` or a secret manager.

To enable OCR on Windows, install a Tesseract binary and ensure it is on `PATH` (or configure pytesseract's executable path in the environment). Installing the Python package alone does not install the binary. PDF extraction first reads selectable text, then OCRs up to five pages under pixel and per page timeout limits. Image OCR applies a 40 megapixel cap and timeout. DOCX extraction bounds the expanded archive size.

## Frontend setup

In a second PowerShell window:

```powershell
cd frontend
npm install
npm run dev
```

The frontend defaults to `http://localhost:8000/api`; use `VITE_API_URL` only if the backend has a different address. Do not expose provider keys in frontend variables.

## Tests

Create a dedicated disposable PostgreSQL database and point `TEST_DATABASE_URL` at it. Tests create and drop their tables, so never point it at a database with data to keep.

```powershell
cd backend
$env:TEST_DATABASE_URL = "postgresql+psycopg://jobshield:YOUR_PASSWORD@localhost:5432/jobshield_test"
$env:JWT_SECRET_KEY = "a-test-only-secret-with-more-than-32-characters"
$env:LLM_PROVIDER = "none"
$env:TAVILY_API_KEY = ""
python -m pytest -q
```

Frontend checks:

```powershell
cd frontend
npm test
npm run build
npm audit
```

## API use

Authenticate and create or select a submission, then call:

```http
POST /api/investigations/verification/{verification_id}
Authorization: Bearer <token>
```

The response includes the investigation ID and queued status. Poll `GET /api/investigations/{id}` until completion. Download JSON with `GET /api/investigations/{id}/download` or PDF with `GET /api/investigations/{id}/download/pdf`. All report endpoints enforce ownership. The UI starts an investigation after scanner intake and from the Company, Recruiter and Offer modules. Public URL intake validates and fetches text pages only within the bounds in the architecture guide.

## Troubleshooting

- Check `/api/system/capabilities` for provider readiness. It never returns secret values.
- If OCR is unavailable, verify the Tesseract executable is installed and reachable on `PATH`.
- If migrations fail, verify PostgreSQL is running, credentials are correct and `DATABASE_URL` uses the `postgresql+psycopg` driver.
- If a report says there is insufficient evidence, provide more context or enable configured public research. That status is deliberate when the available input does not support a meaningful conclusion.
