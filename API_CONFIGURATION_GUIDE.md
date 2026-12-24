# API configuration and verification

Provider secrets are read by FastAPI from `backend/.env`. They are not sent to React or returned by `/api/system/capabilities`. Keep this file out of version control. `backend/.env.example` contains blank key placeholders.

## Settings

| Setting | Purpose | Current local default |
| --- | --- | --- |
| `LLM_PROVIDER` | Primary analysis provider: `none`, `openai`, or `gemini` | `gemini` in the local `.env`; `none` in `.env.example` |
| `LLM_MODEL` | OpenAI model | `gpt-4o-mini` |
| `GEMINI_MODEL` | Gemini model | `gemini-3.1-flash-lite` |
| `OPENAI_API_KEY` | Server-side OpenAI credential | Configure privately |
| `GEMINI_API_KEY` | Server-side Gemini credential | Configure privately |
| `TAVILY_API_KEY` | Server-side Tavily search credential | Configure privately |
| `TESSERACT_CMD` | Optional explicit Tesseract executable path | Blank; backend checks PATH and standard Windows install path |

Changing the selected provider requires restarting the backend. If both LLM keys exist and the primary call fails, the investigation agent attempts the other configured provider and records the provider/model in its status metadata. It does not call both providers on a successful primary request. Tavily is used by the Web Research agent.

Scanned PDF and image OCR uses Tesseract. The backend checks `PATH` and, on Windows, detects `C:\Program Files\Tesseract-OCR\tesseract.exe` and adds that installation directory to the current backend process PATH. Set `TESSERACT_CMD` for a nonstandard executable path.

## Readiness endpoint

`GET /api/system/capabilities` returns per-provider `VERIFIED`, `CONFIGURED BUT NOT VERIFIED`, `FAILED`, or `NOT CONFIGURED`. A key alone is never called ready. Verification state is held in the current API process; after restart, a configured key returns to `CONFIGURED BUT NOT VERIFIED` until a real call succeeds. `POST /api/system/capabilities/verify` is authenticated and makes a live request. It is limited to one check per provider per user every 30 seconds per process.

## Live request record for this workspace

Checked 2026-12-23 during this project session:

| Provider | Result | Evidence |
| --- | --- | --- |
| Gemini | **VERIFIED** | A real `generateContent` call returned text using `gemini-3.1-flash-lite`. The previous configured `gemini-3.8-flash` probe timed out; the supported model listing exposed `gemini-3.1-flash-lite`, which completed successfully. |
| Tavily | **VERIFIED** | A real search returned five titled Cisco Careers sources, including software-engineering listings on `careers.cisco.com`. The agent still treats snippets as unverified leads. |
| OpenAI | **FAILED** | Model-list access returned HTTP 200 and listed models, but actual completion requests using `gpt-4o-mini` and `gpt-4.1-mini` returned HTTP 429 (rate limit or quota). No completion was received. |

The active local `LLM_PROVIDER` was set to Gemini because that provider completed a live inference request. OpenAI remains configured for fallback, but will only work if the account's quota/rate limit permits inference. No secret values are included here.

## Troubleshooting

- `FAILED` with HTTP 429: inspect provider quota, billing, and rate limits; this cannot be fixed by changing the local key name.
- HTTP 401/403: confirm key validity, model access, and API enablement in the provider account.
- HTTP 404: select a currently supported model and restart the backend.
- Timeout/network failure: retry from Settings after the cooldown and verify service/network access.
- Tavily results are leads. Company or recruiter identity, job authenticity, and employer authority are not verified solely by a matching brand name or search result.

## Career and investigation presentation notes

Career history is fetched from the authenticated `GET /api/career` route and remains scoped to the signed-in account. The coach compares only skill vocabulary actually found in supplied job text. Without identifiable requirements, it marks comparison as unavailable instead of presenting the resume's own skills as matched requirements. Skill and experience detections are text signals, not verified credentials or employment.

Investigation pages render source descriptions with a small safe Markdown renderer. Links are restricted to HTTP(S), and raw HTML remains text. Public search snippets are classified by relevance and claimed source type; a company-name/domain match alone does not authenticate ownership or hiring authority. Salary ranges are not assessed as abnormal without reliable market comparison data.

## Production and test isolation update

Backend test setup now requires a distinct `TEST_DATABASE_URL` for integration fixtures. It is loaded before application imports; when absent, only database-dependent tests skip and the imported application engine uses an unreachable sentinel. The LangGraph worker blocks test-time calls unless its bound engine matches the verified test URL. Render production settings and provider-secret handling are documented in `PRODUCTION_ENVIRONMENT_GUIDE.md`.
