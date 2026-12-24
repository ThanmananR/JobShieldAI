# Architecture

## Runtime

React/Vite calls a FastAPI service with bearer-token authentication. SQLAlchemy persists accounts, submissions, uploads, investigations, agent executions, evidence, career assessments, and safety alerts in PostgreSQL. Alembic upgrades the existing schema. Provider secrets remain in the backend environment.

```mermaid
flowchart LR
  UI[React workspace] --> API[FastAPI authenticated routes]
  API --> DB[(PostgreSQL)]
  API --> Graph[LangGraph investigation]
  Graph --> Rule[Extractors and rule checks]
  Graph --> LLM[Gemini or OpenAI]
  Graph --> Search[Tavily public research]
  Graph --> Risk[Evidence linked risk assessment]
  Risk --> DB
  API --> Career[Resume and career assessment]
  Career --> DB
  UI --> Reports[PDF and JSON report endpoints]
```

## Data ownership and persistence

All investigation, career, alert, and report queries scope data by authenticated `user_id`. Career assessments reference a private resume upload record. High and critical investigation completion creates one alert per investigation; a unique constraint prevents duplicates. Migration `0005_safety_alerts` backfills existing completed/partial high and critical investigations. Alert read and resolved timestamps persist in PostgreSQL.

## Investigation and safety boundaries

LangGraph chooses relevant specialists from submitted content. Extracted fields and risk indicators are tied to submitted text or public search/page evidence. The URL fetcher validates DNS addresses, pins public connections, bounds redirects/time/response size, and rejects unsafe addresses. OCR, image resolution, upload sizes, and DOCX expanded size are bounded. Resume text is capped before analysis; binary uploads are kept under the configured upload directory.

Career skill matching uses a finite built-in skill vocabulary and explicit text comparisons. Its eligibility result does not infer legal work authorization, formal qualifications, or seniority from missing text. Interview prompts are generated from the selected role and skills; they are practice prompts, not an employer's actual question bank.

## Provider behavior

Provider status reflects real requests, not key presence. The status cache and provider-check cooldown are process-local. Investigations use the configured primary LLM, then one configured alternate after a failed primary request. Tavily evidence remains attributed but is not marked as an independently verified fact. See [API_CONFIGURATION_GUIDE.md](API_CONFIGURATION_GUIDE.md) for the live results and quota limitation.

## Operational limits

Investigation execution uses FastAPI in-process background tasks and the current rate limiter is process-local. Restarting a worker can interrupt in-flight work; multi-worker deployments do not share these limits. Use a durable job queue and shared rate-limiting store before scaling beyond a single process.
