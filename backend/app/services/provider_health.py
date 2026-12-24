"""On-demand real provider probes with process-local verification status."""
from datetime import datetime, timezone
from threading import Lock
import httpx
from app.core.config import settings

_checks: dict[str, dict] = {}
_lock = Lock()


def provider_statuses() -> dict[str, dict]:
    configured = {"openai": bool(settings.openai_api_key), "gemini": bool(settings.gemini_api_key), "tavily": bool(settings.tavily_api_key)}
    result = {}
    with _lock:
        saved = dict(_checks)
    for provider, present in configured.items():
        if not present:
            result[provider] = {"status": "NOT CONFIGURED", "model": None, "checked_at": None, "detail": "API key is not configured."}
        elif provider in saved:
            result[provider] = saved[provider]
        else:
            result[provider] = {"status": "CONFIGURED BUT NOT VERIFIED", "model": None, "checked_at": None, "detail": "No successful live request has been recorded in this API process."}
    return result


def _save(provider: str, status: str, model: str | None, detail: str, sources: list[dict] | None = None) -> dict:
    result = {"status": status, "model": model, "checked_at": datetime.now(timezone.utc).isoformat(), "detail": detail[:180]}
    if sources is not None:
        result["sources"] = sources[:5]
    with _lock:
        _checks[provider] = result
    return {"provider": provider, **result}


def record_success(provider: str, model: str | None = None, detail: str = "A live provider request returned a valid response.") -> None:
    _save(provider, "VERIFIED", model, detail)


def record_failure(provider: str, detail: str, model: str | None = None) -> None:
    _save(provider, "FAILED", model, detail)


def _failure_detail(response: httpx.Response) -> str:
    if response.status_code in {401, 403}:
        return f"Authentication or model access denied (HTTP {response.status_code})."
    if response.status_code == 429:
        return "Rate limit or quota exceeded (HTTP 429)."
    if response.status_code == 402:
        return "Provider billing or account payment is required (HTTP 402)."
    if response.status_code == 404:
        return "Configured model or endpoint was not found (HTTP 404)."
    return f"Provider returned HTTP {response.status_code}."


async def verify_provider(provider: str, query: str | None = None) -> dict:
    provider = provider.lower()
    if provider not in {"openai", "gemini", "tavily"}:
        return {"provider": provider, "status": "FAILED", "model": None, "checked_at": datetime.now(timezone.utc).isoformat(), "detail": "Unknown provider."}
    key = {"openai": settings.openai_api_key, "gemini": settings.gemini_api_key, "tavily": settings.tavily_api_key}[provider]
    if not key:
        return _save(provider, "NOT CONFIGURED", None, "API key is not configured.")
    try:
        async with httpx.AsyncClient(timeout=httpx.Timeout(20, connect=6), follow_redirects=False) as client:
            if provider == "openai":
                model = settings.llm_model
                response = await client.post("https://api.openai.com/v1/chat/completions", headers={"Authorization": f"Bearer {key}"},
                    json={"model": model, "temperature": 0, "max_tokens": 12,
                          "messages": [{"role": "user", "content": "Reply with exactly: JobShield connectivity verified."}]})
                if response.is_error:
                    return _save(provider, "FAILED", model, _failure_detail(response))
                data = response.json()
                if not data.get("choices") or not data["choices"][0].get("message", {}).get("content", "").strip():
                    return _save(provider, "FAILED", model, "The API returned no text completion.")
                return _save(provider, "VERIFIED", data.get("model", model), "Live Chat Completions request returned text.")
            if provider == "gemini":
                model = settings.gemini_model
                response = await client.post(f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent", params={"key": key},
                    json={"contents": [{"role": "user", "parts": [{"text": "Reply with exactly: JobShield connectivity verified."}]}],
                          "generationConfig": {"temperature": 0, "maxOutputTokens": 16}})
                if response.is_error:
                    return _save(provider, "FAILED", model, _failure_detail(response))
                data = response.json()
                candidates = data.get("candidates", [])
                parts = candidates[0].get("content", {}).get("parts", []) if candidates else []
                if not parts or not parts[0].get("text", "").strip():
                    return _save(provider, "FAILED", data.get("modelVersion", model), "The API returned no text completion.")
                return _save(provider, "VERIFIED", data.get("modelVersion", model), "Live Gemini generateContent request returned text.")
            response = await client.post("https://api.tavily.com/search", headers={"Authorization": f"Bearer {key}"},
                json={"query": (query or "Cisco Software Engineer official careers Cisco Careers")[:300], "search_depth": "basic", "max_results": 5,
                      "include_answer": False, "include_raw_content": False})
            if response.is_error:
                return _save(provider, "FAILED", "tavily-search", _failure_detail(response))
            data = response.json()
            results = [item for item in data.get("results", []) if item.get("url", "").startswith(("https://", "http://")) and item.get("title")]
            if not results:
                return _save(provider, "FAILED", "tavily-search", "The API request succeeded but returned no usable titled sources.")
            hosts = list(dict.fromkeys(httpx.URL(item["url"]).host for item in results[:5]))
            sources = [{"title": str(item["title"])[:200], "url": item["url"], "domain": httpx.URL(item["url"]).host} for item in results[:5]]
            return _save(provider, "VERIFIED", "tavily-search", f"Live search returned {len(results)} sources from {len(hosts)} distinct domains.", sources)
    except httpx.TimeoutException:
        return _save(provider, "FAILED", settings.gemini_model if provider == "gemini" else settings.llm_model if provider == "openai" else "tavily-search", "Provider request timed out.")
    except httpx.NetworkError:
        return _save(provider, "FAILED", settings.gemini_model if provider == "gemini" else settings.llm_model if provider == "openai" else "tavily-search", "Network connection to provider failed.")
    except (ValueError, KeyError, IndexError, TypeError):
        return _save(provider, "FAILED", settings.gemini_model if provider == "gemini" else settings.llm_model if provider == "openai" else "tavily-search", "Provider returned an invalid response format.")
