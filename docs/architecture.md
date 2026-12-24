# Application architecture

## Request path

The React browser calls the Axios API client using a bearer JWT. FastAPI routes validate input, authorize the account and call SQLAlchemy persistence or extraction services. PostgreSQL stores users, submissions, uploads, investigations, agent executions, evidence and findings. Verification state is separate from content processing state; `submitted` does not mean checked.

## Processing states

| Input | Processing state examples | Investigation behavior |
| --- | --- | --- |
| Text, company, recruiter | `stored` | Rule extraction and applicable specialists |
| URL | `saved_unchecked`, then investigated | Public text fetch behind SSRF controls, then job/company/research checks |
| Selectable PDF | `text_extracted` | PDF text extraction and agents |
| Scanned PDF | `text_extracted` or `ocr_unavailable` | OCR is attempted if Tesseract is installed |
| DOCX | `text_extracted` | Bounded OOXML extraction and agents |
| Image | `ocr_extracted` or `ocr_unavailable` | OCR is attempted if Tesseract is installed |

## Packages

- `frontend/src`: routes, auth context, persistent theme provider, screens and evidence/report components.
- `backend/app/api/routes`: authentication, scanner, dashboard, module, investigation and system APIs.
- `backend/app/agents`: typed results, extraction, optional LLM/search integrations, specialist checks, LangGraph orchestration and run persistence.
- `backend/app/services`: image/PDF/DOCX extraction, bounded public URL retrieval and rate limiting.
- `backend/alembic/versions`: append only schema migrations.

See [docs/AGENT_ARCHITECTURE.md](AGENT_ARCHITECTURE.md) for graph and evidence details. Every user-facing verification and report query is scoped to the authenticated owner. Uploads use generated server names and stay outside the public frontend directory.
