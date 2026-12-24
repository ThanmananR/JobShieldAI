# Agent architecture

## Investigation flow

1. An authenticated user starts an investigation for an owned submission. The API creates one investigation row and execution rows for the supervisor and each specialist. A duplicate start for a running submission returns the existing run.
2. The runner loads only the submission and any explicitly linked job record owned by the same user. It selects checks based on available input.
3. The LangGraph supervisor marks irrelevant checks skipped and starts applicable specialist nodes. Independent specialists run as sibling graph nodes. Risk assessment waits for those nodes and consolidates their findings; supervisor finalization closes the workflow.
4. Each execution updates status, stage, start/end time, duration and JSON result. Findings and evidence are persisted with the investigation.
5. The report API returns the investigation, agent execution results and evidence. The browser polls while queued or running and can download a JSON copy.

The graph uses a shared typed state with input context, a mergeable results map and the assessment. Graph building is in `backend/app/agents/graph.py`; the background runner and persistence are in `backend/app/agents/runner.py`.

## Agents

| Agent | Work |
| --- | --- |
| Supervisor | Selects relevant checks, marks others skipped, consolidates completion |
| Job Analysis | Extracts job fields and screening indicators from submission text |
| Company Verification | Reviews supplied company and domain cues; reports missing independent validation explicitly |
| Recruiter Verification | Reviews contact/domain cues and flags personal email domains as unverified |
| Offer Letter Analysis | Checks offer text and, when linked, compares it to the user's job submission |
| Web Research | Calls Tavily search when configured and returns attributed public results |
| Fraud Detection | Finds explicit fee requests, urgency and related risk phrases in the provided text |
| Risk Assessment | Aggregates findings into a score/category, confidence, evidence coverage and recommendations |

Not every specialist runs for every input. Missing input produces a skipped execution; unavailable external providers are reported as unavailable. Independent node failures do not prevent sibling checks from finishing.

## Evidence and scoring

Rule based findings cite exact fragments from user submitted text. Currency extraction preserves symbols and original amounts. Optional LLM output is accepted only when its quoted evidence exactly matches the supplied text. Neither user text nor model analysis counts as independent verification. Tavily entries retain result title, URL, retrieval time and snippet as unverified research leads. Submitted public job pages can be fetched safely and are labeled as unverified page content.

Risk scoring combines deterministic finding severity and evidence context. The report also exposes score factors, confidence and evidence coverage. Low evidence may produce `insufficient_evidence`, rather than an unsupported safe or fraudulent verdict. A score is a triage aid, not a probability or legal determination.

## Provider modes

- `LLM_PROVIDER=none`: deterministic rules and extraction only.
- `LLM_PROVIDER=openai`: OpenAI API key and configured model for structured analysis.
- `LLM_PROVIDER=gemini`: Gemini API key and configured model for structured analysis.
- `TAVILY_API_KEY`: enables public web search; no key yields an unavailable Web Research execution when that check is selected.

Keys stay in the backend environment. The capability endpoint exposes provider readiness but not values. Provider failures are surfaced without substituting invented search results. Calls use bounded timeouts and retry only selected transient provider responses.

## Security and operational limits

- API routes scope submissions and reports to the authenticated user. Linked offer records are also ownership checked.
- Submitted page retrieval validates every DNS result as public and pins the outbound connection to a validated IP. Redirects are manually bounded and revalidated; only HTTP(S), ports 80/443, text responses and 2 MB responses are accepted. Tavily calls use a fixed provider endpoint.
- Uploads are size-limited. DOCX archive expansion is capped. Images are capped at 40 megapixels; scanned PDFs use OCR on at most five pages with pixel and timeout limits. Install the Tesseract executable for image and scanned PDF OCR.
- The in-memory rate limiter is per process and defaults to five new investigations per user per minute.
- FastAPI background tasks run inside the API process. A process crash can lose in-flight work; use a durable queue/worker before deploying for sustained production workloads.
- Public search snippets can be stale, incomplete or misleading. No source is labeled verified by search alone.
- Public page text is not independently authenticated. Corporate registry and domain ownership checks are not performed.
- LLM and search APIs send the relevant submitted text or search query to the configured provider. Configure providers only with appropriate user disclosure and data handling.

## Database

Migration `0003_agent_investigations` adds investigation, execution and evidence tables; links generated findings to a run; and supports a related job record for offer comparison. Deleting a submission cascades its investigation. Alembic owns schema changes.

## Provider documentation

- [LangGraph graph concepts](https://langchain-ai.github.io/langgraph/concepts/low_level/) and [StateGraph API](https://reference.langchain.com/python/langgraph/graph/state/StateGraph/compile)
- [Tavily Search API](https://tavilyai.mintlify.app/documentation/api-reference/endpoint/search)
- [OpenAI structured outputs](https://developers.openai.com/api/docs/guides/structured-outputs?api-mode=responses)
- [pytesseract package](https://pypi.org/project/pytesseract/) and [Tesseract installation guidance](https://tesseract-ocr.github.io/tessdoc/Installation.html)
