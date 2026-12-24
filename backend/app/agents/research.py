from datetime import datetime, timezone
import asyncio
import httpx
import re
from difflib import SequenceMatcher
from urllib.parse import urlsplit
from app.agents.extractors import extract_job_fields, normalize_field_value
from app.agents.types import EvidenceItem
from app.core.config import settings
from app.services.provider_health import record_failure, record_success


THIRD_PARTY_HOSTS = {"linkedin.com", "indeed.com", "glassdoor.com", "naukri.com", "monster.com", "foundit.in", "ziprecruiter.com", "wellfound.com"}
STOP_COMPANY_WORDS = {"software", "technology", "technologies", "systems", "services", "solutions", "company", "limited", "ltd", "inc", "corp", "corporation", "group", "the"}


def _company_host_match(host: str, labels: set[str], company_name: str, company_tokens: set[str]) -> bool:
    ordered_tokens = [token for token in re.findall(r"[a-z0-9]+", company_name.lower()) if len(token) > 2 and token not in STOP_COMPANY_WORDS]
    compact_company = "".join(ordered_tokens)
    compact_labels = {re.sub(r"[^a-z0-9]", "", label) for label in labels}
    return bool(company_tokens.intersection(labels) or (compact_company and compact_company in compact_labels))


def classify_public_source(url: str, title: str, excerpt: str, company_name: str = "", job_title: str = "", submitted_domain: str | None = None) -> str:
    host = (urlsplit(url).hostname or "").lower().removeprefix("www.")
    labels = set(host.split("."))
    content = f"{title} {excerpt}".lower()
    company_tokens = {token for token in re.findall(r"[a-z0-9]+", company_name.lower()) if len(token) > 2 and token not in STOP_COMPANY_WORDS}
    role_tokens = {token for token in re.findall(r"[a-z0-9]+", job_title.lower()) if len(token) > 2 and token not in {"engineer", "developer", "analyst", "manager", "role", "position"}}
    submitted_match = bool(submitted_domain and (host == submitted_domain or host.endswith("." + submitted_domain)))
    company_host_match = _company_host_match(host, labels, company_name, company_tokens)
    content_tokens = set(re.findall(r"[a-z0-9]+", content))
    company_text_match = bool(company_tokens.intersection(content_tokens))
    role_text_match = bool(role_tokens.intersection(set(re.findall(r"[a-z0-9]+", content))))
    third_party = any(host == domain or host.endswith("." + domain) for domain in THIRD_PARTY_HOSTS)
    career_terms = any(term in (host + " " + url + " " + title).lower() for term in ("career", "jobs", "job", "recruit"))
    if company_tokens and not (company_host_match or company_text_match or submitted_match):
        return "Unrelated result; company identity tokens do not match"
    if submitted_match:
        return "Submitted-domain match; ownership is not authenticated"
    if company_host_match and career_terms:
        return "Possible official careers source; hostname/name match only, ownership not authenticated"
    if company_host_match:
        return "Possible official company source; hostname/name match only, ownership not authenticated"
    if third_party:
        return "Third-party recruitment source; employer relationship not authenticated"
    if not company_text_match and not role_text_match:
        return "Unrelated result; do not use as evidence for this company or role"
    return "Unverified public claim; relevance does not authenticate the source"


def public_relevance(url: str, title: str, excerpt: str, company_name: str = "", job_title: str = "", submitted_domain: str | None = None) -> tuple[str, float]:
    category = classify_public_source(url, title, excerpt, company_name, job_title, submitted_domain)
    if category.startswith("Unrelated result"):
        return "Unrelated", 0.05
    host = (urlsplit(url).hostname or "").lower().removeprefix("www.")
    labels = set(host.split("."))
    company_tokens = {token for token in re.findall(r"[a-z0-9]+", company_name.lower()) if len(token) > 2 and token not in STOP_COMPANY_WORDS}
    role_tokens = {token for token in re.findall(r"[a-z0-9]+", job_title.lower()) if len(token) > 2 and token not in {"engineer", "developer", "analyst", "manager", "role", "position"}}
    content = f"{title} {excerpt}".lower()
    company_host_match = _company_host_match(host, labels, company_name, company_tokens)
    company_text_match = bool(company_tokens.intersection(set(re.findall(r"[a-z0-9]+", content))))
    role_match = bool(role_tokens.intersection(set(re.findall(r"[a-z0-9]+", content))))
    score = .85 if company_host_match else .68 if company_text_match else .38
    if role_match:
        score = min(.98, score + .1)
    if category.startswith("Third-party"):
        score = min(score, .72)
    label = "High relevance" if score >= .85 else "Medium relevance" if score >= .6 else "Low relevance"
    return label, round(score, 2)


def _tokens(value: str) -> set[str]:
    return set(re.findall(r"[a-z0-9]+", (value or "").lower()))


def _listing_title(title: str, fields: dict) -> str | None:
    explicit = normalize_field_value(fields.get("job_title"))
    if explicit:
        return explicit
    candidate = re.split(r"\s*[|]\s*", title or "", maxsplit=1)[0]
    candidate = re.split(r"\s+[–-]\s+Job\s+ID\s*[:#]?", candidate, maxsplit=1, flags=re.I)[0]
    candidate = re.sub(r"\s+[–-]\s*(?:Amazon\.jobs|AtoZ\s+Amazon)\s*$", "", candidate, flags=re.I)
    candidate = normalize_field_value(candidate)
    return candidate if candidate and len(_tokens(candidate)) >= 2 else None


def analyze_job_listing(item: EvidenceItem, submitted: dict) -> dict:
    """Compare a public result with the submitted listing without conflating related jobs."""
    title = item.source_title or ""
    excerpt = item.source_excerpt or ""
    fields, _ = extract_job_fields(f"{title}\n{excerpt}")
    listed_id = normalize_field_value(fields.get("job_id"))
    if listed_id:
        listed_id = re.sub(r"[^A-Za-z0-9_-]", "", listed_id)
    if not listed_id and item.source_url:
        path_match = re.search(r"/jobs/(?:job/)?([0-9]{5,})(?:/|$)", urlsplit(item.source_url).path, re.I)
        listed_id = path_match.group(1) if path_match else None
    listed_company = normalize_field_value(fields.get("company_name"))
    listed_title = _listing_title(title, fields)
    listed_location = normalize_field_value(fields.get("location"))

    submitted_id = normalize_field_value(submitted.get("job_id"))
    if submitted_id:
        submitted_id = re.sub(r"[^A-Za-z0-9_-]", "", submitted_id)
    submitted_company = normalize_field_value(submitted.get("company_name")) or ""
    submitted_title = normalize_field_value(submitted.get("job_title")) or ""
    submitted_location = normalize_field_value(submitted.get("location"))

    company_match = None
    if submitted_company and listed_company:
        submitted_tokens, listed_tokens = _tokens(submitted_company), _tokens(listed_company)
        company_match = bool(submitted_tokens and listed_tokens and
                             (submitted_tokens <= listed_tokens or listed_tokens <= submitted_tokens))
    elif submitted_company:
        host = (urlsplit(item.source_url).hostname or "").lower() if item.source_url else ""
        claimed_context = _tokens(f"{title} {host}")
        submitted_tokens = _tokens(submitted_company)
        company_match = bool(submitted_tokens and submitted_tokens <= claimed_context)
    title_score = None
    title_compatible = None
    if submitted_title and listed_title:
        submitted_tokens, listed_tokens = _tokens(submitted_title), _tokens(listed_title)
        overlap = len(submitted_tokens & listed_tokens) / max(1, len(submitted_tokens))
        title_score = round(max(overlap, SequenceMatcher(None, submitted_title.casefold(), listed_title.casefold()).ratio()), 2)
        title_compatible = title_score >= 0.6
    location_compatible = None
    if submitted_location and listed_location:
        left, right = " ".join(sorted(_tokens(submitted_location))), " ".join(sorted(_tokens(listed_location)))
        location_compatible = (left == right or left in right or right in left or
                               ("india" in _tokens(submitted_location) and "india" in _tokens(listed_location)))

    exact_match_status = "not_established"
    if submitted_id and listed_id:
        if submitted_id.casefold() != listed_id.casefold():
            exact_match_status = "mismatch"
        elif company_match is False or title_compatible is False or location_compatible is False:
            exact_match_status = "mismatch"
        elif company_match is True and title_compatible is True:
            exact_match_status = "exact_match"
        else:
            exact_match_status = "not_established"
    direct = exact_match_status == "exact_match"
    category_match = re.search(r"Source category:\s*(.*?)(?:\.\s*Relevance:|$)", item.statement, re.I)
    relevance_match = re.search(r"Relevance:\s*([^.(]+)\s*\(([0-9.]+)\)", item.statement, re.I)
    retrieved_match = re.search(r"Retrieved at\s+([^\s.]+(?:\.[0-9]+)?(?:Z|[+-][0-9:]+))", item.statement, re.I)
    retrieved_at = retrieved_match.group(1).rstrip(".") if retrieved_match else None
    if exact_match_status == "mismatch" and submitted_id and listed_id and submitted_id.casefold() != listed_id.casefold():
        relationship = "related_but_different_listing" if company_match is True else "different_company_or_listing"
        relationship_text = "Related listing" if company_match is True else "Discovered listing"
        explanation = f"{relationship_text} has job ID {listed_id}; submitted job ID {submitted_id} does not match. It is contextual only, not direct verification evidence."
    elif exact_match_status == "mismatch":
        relationship = "listing_details_mismatch"
        explanation = "The listing ID matches but company, role, or location details are incompatible; it cannot verify the submitted listing."
    elif direct:
        relationship = "exact_submitted_listing"
        explanation = "Job ID, company, and role are compatible with the submitted listing. The public source itself remains unauthenticated."
    else:
        relationship = "exact_match_not_established"
        explanation = "The source does not provide enough matching listing details to confirm the submitted job ID."
    return {"company": listed_company, "job_title": listed_title, "job_id": listed_id, "location": listed_location,
            "source_url": item.source_url, "source_title": title,
            "source_category": category_match.group(1).strip() if category_match else "Unclassified public source",
            "retrieved_at": retrieved_at,
            "relevance": {"classification": relevance_match.group(1).strip(), "score": float(relevance_match.group(2))} if relevance_match else None,
            "submitted_job_id": submitted_id, "exact_match_status": exact_match_status,
            "company_match": company_match, "title_relevance_score": title_score,
            "role_compatible": title_compatible, "location_compatible": location_compatible,
            "direct_verification_evidence": direct, "relationship": relationship, "explanation": explanation}


async def search_public_evidence(query: str, submitted_domain: str | None = None, company_name: str = "", job_title: str = "") -> tuple[list[EvidenceItem], str]:
    if not settings.tavily_api_key:
        return [], "missing_api_key"
    try:
        async with httpx.AsyncClient(timeout=httpx.Timeout(20, connect=5), follow_redirects=False) as client:
            data = None
            for attempt in range(2):
                response = await client.post("https://api.tavily.com/search",
                    headers={"Authorization": f"Bearer {settings.tavily_api_key}"},
                    json={"query": query[:300], "search_depth": "basic", "max_results": 5,
                          "include_answer": False, "include_raw_content": False})
                if response.status_code in {429, 500, 502, 503, 504} and attempt == 0:
                    await asyncio.sleep(.35)
                    continue
                response.raise_for_status()
                data = response.json()
                break
            else:
                return [], "provider_error"
        if not isinstance(data, dict) or not isinstance(data.get("results", []), list):
            record_failure("tavily", "Search provider returned an invalid response.", "tavily-search")
            return [], "provider_error"
        results = []
        seen = set()
        for item in data.get("results", [])[:5]:
            url = item.get("url", "")
            if not url.startswith(("http://", "https://")):
                continue
            normalized_url = url.split("#", 1)[0].rstrip("/").lower()
            if normalized_url in seen:
                continue
            seen.add(normalized_url)
            title = str(item.get("title", "Public search result"))[:500]
            excerpt = str(item.get("content", ""))[:5000]
            source_note = classify_public_source(url, title, excerpt, company_name, job_title, submitted_domain)
            relevance, score = public_relevance(url, title, excerpt, company_name, job_title, submitted_domain)
            results.append(EvidenceItem(evidence_type="public_search",
                statement=f"Source category: {source_note}. Relevance: {relevance} ({score:.2f}). Search result is unverified. Retrieved at {datetime.now(timezone.utc).isoformat()}.",
                source_title=title, source_url=url, source_excerpt=excerpt, is_verified_fact=False))
        if results:
            record_success("tavily", "tavily-search", "Investigation research request returned titled public sources.")
        return results, "completed" if results else "no_results"
    except httpx.HTTPStatusError as error:
        record_failure("tavily", f"Search provider returned HTTP {error.response.status_code}.", "tavily-search")
        return [], "provider_error"
    except (httpx.HTTPError, ValueError, TypeError):
        record_failure("tavily", "Search provider network request failed.", "tavily-search")
        return [], "provider_error"
