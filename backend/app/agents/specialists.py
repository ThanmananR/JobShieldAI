import asyncio
import re
from datetime import datetime, timezone
from datetime import datetime, timezone
from app.agents.extractors import EMAIL_RE, PHONE_RE, classify_compensation, classify_payment, extract_job_fields, find_urls, job_red_flags, normalize_field_value, parse_url, recruiter_findings, offer_findings
from app.agents.llm import assess_with_llm
from app.agents.research import analyze_job_listing, search_public_evidence
from app.agents.types import AgentResult, EvidenceItem, Finding
from app.services.safe_fetch import fetch_public_page


async def job_analysis(context: dict) -> AgentResult:
    text = context.get("content", "")
    if not text.strip():
        return AgentResult(agent_name="Job Analysis Agent", status="skipped", summary="No readable job text was available.")
    fields, evidence = extract_job_fields(text)
    findings = job_red_flags(text)
    ai_status = "not_requested"
    if context.get("llm_enabled"):
        assessment, ai_status = await assess_with_llm(text)
        if assessment:
            for item in assessment.extracted_fields:
                normalized_value = normalize_field_value(item.value)
                if normalized_value is None:
                    continue
                # LLM quotes are useful only when rule-based extraction can
                # identify the same field from a labelled source. In
                # particular, scraped currency tokens and placeholder names
                # must not become factual salary/contact values.
                if item.field in {"salary", "recruiter_name", "experience"} and item.field not in fields:
                    continue
                fields.setdefault(item.field, normalized_value)
                evidence.append(EvidenceItem(evidence_type="model_assessment", statement=f"AI suggested {item.field.replace('_', ' ')}; the cited phrase is present in the submitted text, but the field is not externally confirmed.", source_title="AI-assisted extraction", source_excerpt=item.quote))
            for item in assessment.flags:
                label = item.label.casefold()
                if item.quote not in text:
                    continue
                if "date" in label and "future" in label:
                    if not _future_posting_date_quote(item.quote):
                        continue
                if "commitment" in label and re.search(r"\b(?:academic projects|classes|other internships|full[- ]time|\d+\s*hours\s*/\s*week|consecutive weeks)\b", item.quote, re.I):
                    continue
                if any(term in label for term in ("payment", "fee", "deposit", "registration")) and classify_payment(text)[0] != "demand_detected":
                    continue
                if any(term in label for term in ("unpaid", "stipend", "compensation", "pay uncertainty", "uncertain compensation")) and classify_compensation(text)[0] != "unpaid_explicit":
                    continue
                if any(term in label for term in ("official website", "missing website", "missing recruiter", "recruiter information absent")):
                    continue
                findings.append(Finding(label=item.label, detail=item.description + " AI-generated assessment; corroborate before relying on it.", severity=item.severity, evidence=item.quote))
            evidence.append(EvidenceItem(evidence_type="model_assessment", statement=assessment.summary, source_title="AI-generated summary", is_verified_fact=False))
    evidence.append(EvidenceItem(evidence_type="submitted_content", statement="Text supplied by the account holder; source and accuracy have not been independently confirmed.", source_title="User submission", source_excerpt=text[:3000]))
    return AgentResult(agent_name="Job Analysis Agent", status="completed" if ai_status not in {"provider_error", "unsupported_provider"} else "partial",
                       summary=f"Extracted {len(fields)} structured fields and found {len(findings)} evidence-linked indicators. These are screening signals, not a fraud verdict.",
                       findings=findings, evidence=evidence, metadata={"extracted_fields": fields, "llm_status": ai_status})


def _future_posting_date_quote(quote: str) -> bool:
    """Accept date-risk claims only for a clearly labeled future posting date."""
    if not re.search(r"\b(?:posted|posting date)\b", quote, re.I):
        return False
    match = re.search(r"\b(20\d{2})[-/](\d{1,2})[-/](\d{1,2})\b", quote)
    posted = None
    if match:
        try:
            posted = datetime.strptime("-".join(match.groups()), "%Y-%m-%d").date()
        except ValueError:
            return False
    if posted is None:
        for pattern, date_format in ((r"\b([A-Za-z]{3,9}\s+\d{1,2},?\s+20\d{2})\b", "%b %d, %Y"),):
            match = re.search(pattern, quote)
            if not match:
                continue
            raw = match.group(1).replace(",", "")
            for candidate_format in (date_format, "%B %d %Y", "%b %d %Y"):
                try:
                    posted = datetime.strptime(raw, candidate_format).date()
                    break
                except ValueError:
                    pass
    return bool(posted and posted > datetime.now(timezone.utc).date())


async def company_verification(context: dict) -> AgentResult:
    text = context.get("extracted_content") or context.get("content", "")
    fields, _ = extract_job_fields(text)
    analyzed = context.get("job_analysis_fields", {}) or {}
    company = str(context.get("company_name") or fields.get("company_name") or analyzed.get("company_name") or "").strip()
    job_title = str(context.get("job_title") or fields.get("job_title") or analyzed.get("job_title") or "").strip()
    submitted_job = {"company_name": company, "job_title": job_title,
                     "job_id": normalize_field_value(context.get("job_id") or fields.get("job_id") or analyzed.get("job_id")),
                     "location": normalize_field_value(context.get("location") or fields.get("location") or analyzed.get("location"))}
    if not company:
        return AgentResult(agent_name="Company Verification Agent", status="skipped",
                           summary="Company verification was skipped because no company name was supplied or extracted.",
                           metadata={"verification_status": "not_attempted", "reason": "missing_company_name"})

    findings = []
    evidence_items = [EvidenceItem(evidence_type="submitted_content",
        statement="This company name and role were supplied or extracted from user-provided content; neither is independently verified.",
        source_title="User submission", source_excerpt=" | ".join(value for value in (company, job_title) if value)[:5000])]
    user_website = str(context.get("company_website_url") or fields.get("official_website") or "").strip()
    source_url = user_website or (context.get("url", "") if context.get("input_type") == "url" else "")
    user_provided_website = user_website or (source_url if context.get("input_type") == "url" else None)
    website_origin = "user_provided" if source_url else "not_supplied"
    fetched = context.get("company_url_page") or context.get("url_page") or {}
    research_status = "not_needed_url_supplied" if source_url else "not_started"
    public_evidence = [EvidenceItem.model_validate(item) for item in (context.get("research_evidence") or [])]
    if not source_url and not context.get("research_was_attempted"):
        query = " ".join(part for part in (f'"{company}"', job_title,
                                              f'job ID "{submitted_job["job_id"]}"' if submitted_job["job_id"] else "",
                                              "official website business identity company profile careers contact complaints warnings") if part).strip()
        public_evidence, research_status = await search_public_evidence(query, company_name=company, job_title=job_title)
    elif not source_url:
        research_status = context.get("research_status", "no_results")

    excluded_unrelated = sum("Unrelated result" in item.statement for item in public_evidence)
    relevant_evidence = [item for item in public_evidence if "Unrelated result" not in item.statement]
    job_listing_checks = []
    submitted_listing_page = context.get("url_page") or {} if context.get("input_type") == "url" else {}
    submitted_page_evidence = None
    if submitted_listing_page.get("status") == "completed" and submitted_listing_page.get("text"):
        submitted_page_url = submitted_listing_page.get("final_url") or context.get("url")
        retrieval_url = submitted_listing_page.get("source_url")
        submitted_page_evidence = EvidenceItem(evidence_type="public_page",
            statement=f"The user-submitted public listing page was retrieved through the SSRF-protected fetcher at {datetime.now(timezone.utc).isoformat()}" + (f" using its official public requisition endpoint {retrieval_url}." if retrieval_url else ".") + " Listing fields are visible source content; employer ownership and hiring authority remain separate checks.",
            source_title=f"Submitted public job listing — {job_title or company}", source_url=submitted_page_url,
            source_excerpt=submitted_listing_page["text"][:5000])
        check = analyze_job_listing(submitted_page_evidence, submitted_job)
        if check["job_id"] or check["role_compatible"] is not None:
            job_listing_checks.append(check)
    for item in public_evidence:
        check = analyze_job_listing(item, submitted_job)
        if check["job_id"] or check["role_compatible"] is not None or re.search(r"\b(?:job|intern|position|opening|vacancy)\b", (item.source_title or "") + " " + (item.source_excerpt or ""), re.I):
            job_listing_checks.append(check)
            item.statement = (item.statement + " Listing-level match: " + check["explanation"]).strip()
    discovered_website = None
    for item in relevant_evidence:
        if item.source_url and any(category in item.statement for category in ("Possible official careers source", "Possible official company source")):
            discovered_website = item.source_url
            break
    if not source_url and discovered_website:
        source_url = discovered_website
        website_origin = "discovered"
        try:
            fetched = await asyncio.wait_for(asyncio.to_thread(fetch_public_page, source_url), timeout=12)
        except Exception as error:
            fetched = {"status": "unavailable", "error": type(error).__name__, "final_url": source_url, "text": ""}
    metadata = parse_url(source_url) if source_url else {}
    final_url = fetched.get("final_url") or source_url or None
    relevant_sources = len(relevant_evidence)
    evidence_items.extend(public_evidence)
    if submitted_page_evidence:
        evidence_items.append(submitted_page_evidence)
    if metadata:
        host = metadata["hostname"]
        evidence_items.append(EvidenceItem(evidence_type="domain_metadata",
            statement=f"Website {website_origin.replace('_', ' ')}; hostname parsed. Website existence and a company-name match do not authenticate ownership, registration, or hiring authority. Retrieved at {datetime.now(timezone.utc).isoformat()}.",
            source_title="Company website URL", source_url=final_url,
            source_excerpt=f"Company: {company}; host: {host}; origin: {website_origin}"))
        if fetched.get("status") == "completed" and fetched.get("text"):
            evidence_items.append(EvidenceItem(evidence_type="public_page",
                statement=f"Readable public website content was retrieved using the existing SSRF-protected fetch at {datetime.now(timezone.utc).isoformat()}. The content is a public claim and does not independently authenticate company ownership.",
                source_title=f"Public website on {host}", source_url=final_url, source_excerpt=fetched["text"][:5000]))
            relevant_sources += 1
        else:
            findings.append(Finding(label="Company website could not be accessed", detail="The URL was available, but a readable public page was not retrieved. This does not establish that the company or website is invalid.", severity="info", evidence=host, source_url=final_url))
    if relevant_sources:
        detail = f"Reviewed {relevant_sources} relevant public source(s). They may support public presence, but do not independently establish legal identity, registration, domain ownership, or authority to hire."
    elif research_status == "missing_api_key":
        detail = "No website was supplied, and public research is not configured; independent company identity evidence is missing."
    elif research_status == "provider_error":
        detail = "No website was supplied, and the public research provider returned an error; independent company identity evidence is missing."
    else:
        detail = "The company name could not be matched to relevant independent identity evidence. A company-controlled source, verifiable registry source, or independently sourced contact is still needed."
    findings.append(Finding(label="Company identity is not independently authenticated", detail=detail + " Verify manually before relying on the opportunity.", severity="info", evidence=company, source_url=final_url))
    exact_listing = next((item for item in job_listing_checks if item["direct_verification_evidence"]), None)
    different_ids = [item for item in job_listing_checks if item["relationship"] == "related_but_different_listing"]
    if exact_listing:
        job_listing_status = "exact_match_confirmed"
        job_listing_explanation = "A public listing has a matching submitted ID, company, and compatible role. Source authenticity and hiring authority remain separate checks."
    elif different_ids:
        job_listing_status = "exact_submitted_listing_not_confirmed"
        job_listing_explanation = f"Submitted job ID {submitted_job['job_id']} was not independently confirmed. A related listing with ID {different_ids[0]['job_id']} was found; it is not evidence for the submitted job."
        for item in different_ids:
            findings.append(Finding(label="Related but different job listing", detail=item["explanation"], severity="info",
                                    evidence=f"Submitted ID {submitted_job['job_id']} / discovered ID {item['job_id']}", source_url=item["source_url"]))
    elif submitted_job["job_id"]:
        job_listing_status = "exact_submitted_listing_not_confirmed"
        job_listing_explanation = f"Submitted job ID {submitted_job['job_id']} was not independently confirmed by an exact matching listing."
    else:
        job_listing_status = "not_established"
        job_listing_explanation = "The submission did not contain a usable job ID, so an exact listing match could not be established."
    outcome = "partially_verified" if metadata and fetched.get("status") == "completed" and fetched.get("text") else "insufficient_evidence"
    summary = ("Partially Verified: a public website was accessible, but its ownership and the company's legal identity and hiring authority were not independently authenticated." if outcome == "partially_verified" else
               f"Insufficient Evidence: company verification was attempted for {company}, but legal identity and hiring authority could not be reliably confirmed. Verify through an independently sourced company contact.")
    return AgentResult(agent_name="Company Verification Agent", status="completed", summary=summary,
        findings=findings, evidence=evidence_items,
        metadata={"company_name": company, "job_title": job_title, "domain": metadata.get("hostname"), "final_url": final_url,
                  "verification_status": outcome, "verification_outcome": outcome.replace("_", " ").title(), "research_status": research_status,
                  "relevant_source_count": relevant_sources, "excluded_unrelated_result_count": excluded_unrelated,
                  "user_provided_website": user_provided_website, "discovered_website": discovered_website,
                  "website_display_status": ("Website found – ownership not independently verified." if website_origin == "discovered" else
                                              "Website provided – ownership not independently verified." if source_url else "Website not supplied."),
                  "website_ownership_status": "not_independently_verified" if source_url else "not_applicable",
                  "website_verification_status": "accessible" if fetched.get("status") == "completed" and fetched.get("text") else "not_accessible" if source_url else "not_supplied",
                  "identity_check": "not_independently_verified", "submitted_job_id": submitted_job["job_id"],
                  "job_listing_verification_status": job_listing_status, "job_listing_explanation": job_listing_explanation,
                  "job_listing_checks": job_listing_checks})


def recruiter_verification(context: dict) -> AgentResult:
    text = context.get("content", "")
    research_items = [EvidenceItem.model_validate(item) for item in (context.get("research_evidence", []) or []) if "Unrelated result" not in (item.get("statement", "") if isinstance(item, dict) else item.statement)]
    research_items.extend(EvidenceItem.model_validate(item) for item in (context.get("company_verification_evidence", []) or [])
                          if (item.get("evidence_type") if isinstance(item, dict) else item.evidence_type) == "public_page")
    if context.get("company_website_text"):
        research_items.append(EvidenceItem(evidence_type="public_page", statement="Contact details found on a public company website; website ownership and contact association are not independently authenticated.", source_title="Company website", source_url=context.get("company_website_final_url") or context.get("company_website_url"), source_excerpt=context["company_website_text"][:5000]))
    for item in context.get("job_analysis_evidence", []) or []:
        evidence_item = EvidenceItem.model_validate(item)
        quote = evidence_item.source_excerpt or ""
        if evidence_item.evidence_type == "model_assessment" and (EMAIL_RE.search(quote) or PHONE_RE.search(quote)):
            research_items.append(evidence_item)
    fields, _ = extract_job_fields(text)
    fields.update(context.get("job_analysis_fields", {}) or {})
    fields = {key: normalize_field_value(value) for key, value in fields.items()}
    research_company_url = next((item.source_url for item in research_items if item.source_url and any(category in item.statement for category in ("Possible official company source", "Possible official careers source"))), "")
    submitted_url = context.get("company_website_url") or context.get("company_website_final_url") or context.get("url", "") or next(iter(find_urls(text)), "") or research_company_url
    url_meta = parse_url(submitted_url)
    findings, evidence, emails = recruiter_findings(text, url_meta.get("hostname"))
    phones = list(dict.fromkeys(PHONE_RE.findall(text)))
    emails.extend(fields.get("recruitment_emails", []) if isinstance(fields.get("recruitment_emails"), list) else [])
    if fields.get("recruiter_email"):
        emails.append(fields["recruiter_email"])
    if fields.get("recruiter_phone"):
        phones.append(fields["recruiter_phone"])
    all_emails = list(emails)
    for item in research_items:
        source_text = f"{item.source_title or ''}\n{item.source_excerpt or ''}"
        contact_context = _attributed_recruitment_contacts(source_text)
        source_findings, source_evidence, source_emails = recruiter_findings(contact_context, url_meta.get("hostname"))
        findings.extend(source_findings)
        contacts = list(source_emails) + PHONE_RE.findall(source_text)
        all_emails.extend(source_emails)
        phones.extend(PHONE_RE.findall(source_text))
        if contacts:
            evidence.append(item)
            evidence.extend(source_evidence)
    emails = list(dict.fromkeys(all_emails))
    phones = list(dict.fromkeys(phones))
    for phone in phones:
        evidence.append(EvidenceItem(evidence_type="public_search" if any(phone in (item.source_excerpt or "") for item in research_items) else "submitted_content",
            statement="Recruiter phone number was found in available text. Publication source and recruiter association do not establish identity or legitimacy.",
            source_title="Recruitment contact information", source_url=next((item.source_url for item in research_items if phone in (item.source_excerpt or "")), None), source_excerpt=phone))
    recruiter_name = normalize_field_value(fields.get("recruiter_name"))
    recruiter_name_source = "submitted_content" if recruiter_name else None
    if not recruiter_name:
        for item in research_items:
            # A search-result title is not a person's identity. Accept a name
            # only when the source excerpt explicitly labels recruiter/contact.
            found_name = normalize_field_value(extract_job_fields(item.source_excerpt or "")[0].get("recruiter_name"))
            if found_name:
                recruiter_name = found_name
                recruiter_name_source = "public_research_excerpt"
                evidence.append(item)
                break
    if not emails and not phones and not recruiter_name:
        return AgentResult(agent_name="Recruiter Verification Agent", status="skipped", summary="Recruiter name, email, and phone were not provided in the submission or independently found in relevant public research.",
                           metadata={"verification_outcome": "insufficient_evidence", "contact_check": "none_found",
                                     "recruiter_name": None, "recruiter_emails": [], "recruiter_phones": [],
                                     "contact_sources": []})
    outcome = "partially_verified" if emails or phones else "insufficient_evidence"
    summary = ("Partially Verified: contact format and available domain/source relationship were reviewed. Mailbox ownership, phone ownership, recruiter identity, and hiring authority remain unverified."
               if outcome == "partially_verified" else "Insufficient Evidence: a recruiter name was found, but no independently attributable email or phone evidence was available.")
    contact_sources = (["submitted_content"] if any(email in text for email in emails) or any(phone in text for phone in phones) else [])
    if any(item.source_excerpt and (any(email in item.source_excerpt for email in emails) or any(phone in item.source_excerpt for phone in phones)) for item in research_items):
        contact_sources.append("public_research")
    return AgentResult(agent_name="Recruiter Verification Agent", status="completed", summary=summary, findings=findings, evidence=evidence,
                       metadata={"email_domains": [email.rsplit("@", 1)[1].lower() for email in emails], "recruiter_emails": emails,
                                 "recruiter_phones": phones, "recruiter_name": recruiter_name or None,
                                 "recruiter_name_source": recruiter_name_source, "contact_sources": list(dict.fromkeys(contact_sources)),
                                 "verification_outcome": outcome.replace("_", " ").title(), "identity_check": "not_authenticated",
                                 "research_source_count": len(research_items)})


def _attributed_recruitment_contacts(text: str) -> str:
    """Keep public contacts only when nearby text ties them to recruitment."""
    contexts = []
    recruitment_terms = re.compile(r"\b(?:recruit(?:er|ing|ment)|talent acquisition|hiring manager|job application|apply for (?:this|the) (?:job|role)|employment contact)\b", re.I)
    excluded_terms = re.compile(r"\b(?:accommodation|accessibility|disability|privacy|press|media|investor relations)\b", re.I)
    for match in list(EMAIL_RE.finditer(text)) + list(PHONE_RE.finditer(text)):
        nearby = text[max(0, match.start() - 180):min(len(text), match.end() + 180)]
        if excluded_terms.search(nearby) or not recruitment_terms.search(nearby):
            continue
        contexts.append(nearby)
    return "\n".join(dict.fromkeys(contexts))


def offer_letter_analysis(context: dict) -> AgentResult:
    text = context.get("content", "")
    input_type = context.get("input_type", "")
    is_offer = input_type == "offer" or any(term in text.lower() for term in ("offer letter", "letter of employment", "employment offer"))
    if not is_offer:
        return AgentResult(agent_name="Offer Letter Analysis Agent", status="skipped", summary="The submission was not identified as an offer letter.")
    if not text.strip() or input_type in {"image"} and not context.get("extracted_content"):
        return AgentResult(agent_name="Offer Letter Analysis Agent", status="unavailable", summary="No readable offer letter text was available for comparison.")
    fields, findings, evidence = offer_findings(text)
    related_text = context.get("related_job_content", "")
    if related_text:
        related_fields, related_evidence = extract_job_fields(related_text)
        for field_name in ("company_name", "job_title", "salary", "location"):
            offer_value = fields.get(field_name)
            job_value = related_fields.get(field_name)
            if offer_value and job_value and " ".join(offer_value.lower().split()) != " ".join(job_value.lower().split()):
                labels = {"company_name": "Company differs from linked job", "job_title": "Role differs from linked job",
                          "salary": "Salary differs from linked job", "location": "Work location differs from linked job"}
                label = labels[field_name]
                findings.append(Finding(label=label, detail=f"The offer letter {field_name.replace('_', ' ')} differs from the linked job submission. Confirm both documents with the employer before acting.", severity="medium", evidence=f"Offer: {offer_value} | Job: {job_value}"))
                evidence.append(EvidenceItem(evidence_type="submitted_content", statement=f"Text comparison found a {field_name.replace('_', ' ')} mismatch between the offer and linked job content.", source_title="Offer and linked job submission", source_excerpt=f"Offer: {offer_value} | Job: {job_value}"))
        evidence.extend(related_evidence)
    evidence.append(EvidenceItem(evidence_type="submitted_content", statement="Offer letter text was supplied or extracted locally. Issuer and signature authenticity were not verified.", source_title="Submitted offer document", source_excerpt=text[:3000]))
    return AgentResult(agent_name="Offer Letter Analysis Agent", status="completed", summary=f"Reviewed the readable offer content and found {len(findings)} payment or urgency indicators. Employer authenticity is not established.",
                       findings=findings, evidence=evidence, metadata={"extracted_fields": fields, "job_comparison": "performed" if related_text else "not_linked"})


async def web_research(context: dict) -> AgentResult:
    text = context.get("content", "")
    fields, _ = extract_job_fields(text)
    fields.update(context.get("job_analysis_fields", {}) or {})
    url = context.get("url", "") or next(iter(find_urls(text)), "")
    domain = parse_url(url).get("hostname") if url else None
    company = normalize_field_value(context.get("company_name") or fields.get("company_name"))
    role = normalize_field_value(context.get("job_title") or fields.get("job_title"))
    submitted_job_id = normalize_field_value(context.get("job_id") or fields.get("job_id"))
    recruiter = fields.get("recruiter_name")
    emails = EMAIL_RE.findall(text)
    if not company and not domain and not recruiter and not emails:
        return AgentResult(agent_name="Web Research Agent", status="skipped", summary="No company name or public domain was available for a search query.")
    if company:
        query = f'"{company}" {role or ""} {f"job id {submitted_job_id}" if submitted_job_id else ""} official careers job posting company hiring'.strip()
    elif domain:
        query = f'"{domain}" {role or ""} jobs careers recruitment official website'.strip()
    else:
        contact = emails[0].rsplit("@", 1)[1] if emails else ""
        query = f'"{recruiter}" recruiter employment company {contact}'.strip(' "') if recruiter else f'"{contact}" recruiter company employment public'.strip()
    evidence, status = await search_public_evidence(query, domain, company or "", role or "")
    if status == "missing_api_key":
        return AgentResult(agent_name="Web Research Agent", status="unavailable", summary="Public web research is disabled because TAVILY_API_KEY is not configured. No external claim was made.", metadata={"provider_status": status})
    if status == "provider_error":
        return AgentResult(agent_name="Web Research Agent", status="unavailable", summary="The configured search provider did not return results. No external claim was made.", metadata={"provider_status": status})
    findings = []
    submitted_job = {"company_name": company, "job_title": role,
                     "job_id": submitted_job_id, "location": normalize_field_value(context.get("location") or fields.get("location"))}
    job_listing_checks = []
    for item in evidence:
        content = (item.source_title or "") + " " + (item.source_excerpt or "")
        check = analyze_job_listing(item, submitted_job)
        if check["job_id"] or check["role_compatible"] is not None or re.search(r"\b(?:job|intern|position|opening|vacancy)\b", content, re.I):
            job_listing_checks.append(check)
            item.statement = (item.statement + " Listing-level match: " + check["explanation"]).strip()
        if "Unrelated result" not in item.statement and any(term in content.lower() for term in ("scam", "fraud", "recruitment fee", "job scam")):
            findings.append(Finding(label="Search result contains a fraud warning term", detail="A public search snippet contains a warning-related term. Search snippets can refer to unrelated cases and need source review.", severity="medium", evidence=item.source_excerpt[:1000] if item.source_excerpt else None, source_url=item.source_url))
    return AgentResult(agent_name="Web Research Agent", status="completed" if evidence else "partial",
                       summary=f"Retrieved {len(evidence)} public search results at {datetime.now(timezone.utc).isoformat()}. Results are leads, not verified facts.",
                       findings=findings, evidence=evidence, metadata={"provider_status": status, "query": query,
                           "submitted_job_id": submitted_job.get("job_id"), "job_listing_checks": job_listing_checks})


def fraud_detection(context: dict) -> AgentResult:
    text = context.get("content", "")
    if not text.strip():
        return AgentResult(agent_name="Fraud Detection Agent", status="unavailable", summary="There was no readable job or offer content to screen.")
    findings = job_red_flags(text)
    has_recruitment = any(term in text.lower() for term in ("job", "role", "position", "recruit", "offer", "salary", "career"))
    evidence = [EvidenceItem(evidence_type="submitted_content", statement="Pattern screening was limited to literal indicators in user-supplied text. It does not validate the sender or claims.", source_title="User submission", source_excerpt=text[:3000])]
    if not has_recruitment:
        findings.append(Finding(label="Submission context is unclear", detail="The submitted content contains few common job or offer terms. Provide the complete message to improve screening coverage.", severity="info", evidence=text[:300]))
    return AgentResult(agent_name="Fraud Detection Agent", status="completed", summary=f"Pattern screening found {len(findings)} indicators in the supplied text.", findings=findings, evidence=evidence)


def risk_assessment(results: dict, content: str) -> dict:
    all_results = [AgentResult.model_validate(item) for item in results.values()]
    findings_by_key = {}
    for result in all_results:
        for finding in result.findings:
            key = finding.label.casefold().strip()
            existing = findings_by_key.get(key)
            if existing is None:
                findings_by_key[key] = finding
            else:
                severity_rank = {"info": 0, "low": 1, "medium": 2, "high": 3, "critical": 4}
                strongest = finding if severity_rank[finding.severity] > severity_rank[existing.severity] else existing
                evidence = list(dict.fromkeys(part for part in (existing.evidence, finding.evidence) if part))
                findings_by_key[key] = strongest.model_copy(update={"evidence": " | ".join(evidence)[:5000],
                                                                     "source_url": strongest.source_url or finding.source_url})
    weights = {"info": 0, "low": 7, "medium": 15, "high": 28, "critical": 40}
    score_breakdown = [{"label": item.label, "detail": item.detail, "severity": item.severity, "points": weights[item.severity], "evidence": item.evidence, "source_url": item.source_url}
                       for item in findings_by_key.values()]
    score = min(100, sum(item["points"] for item in score_breakdown))
    evidence = [item for result in all_results for item in result.evidence]
    external = [item for item in evidence if item.evidence_type in {"public_search", "public_page"}]
    active = [item for item in all_results if item.status not in {"skipped"}]
    effective = sum(1 if item.status == "completed" else .5 if item.status == "partial" else 0 for item in active)
    coverage = round(effective / max(1, len(active)), 2)
    if not content.strip() or (not evidence and not findings_by_key):
        category = "insufficient_evidence"
        score_value = None
    elif score >= 80:
        category, score_value = "critical_risk", score
    elif score >= 50:
        category, score_value = "high_risk", score
    elif score >= 20:
        category, score_value = "medium_risk", score
    else:
        category, score_value = "low_risk", score
    if category == "insufficient_evidence":
        summary = "There is not enough independent evidence to assign a reliable fraud risk score. This is not a safety clearance."
    elif score == 0:
        summary = "No configured rule detected a listed indicator in the available content. The low screening score is not a safety clearance or proof that the opportunity is genuine."
    else:
        labels = ", ".join(dict.fromkeys(item.label for item in findings_by_key.values()))
        summary = f"The screening score is {score}/100, based on {len(findings_by_key)} distinct evidence-backed indicator(s): {labels}. These signals require review and are not proof of fraud."
    recommendations = ["Verify the role through the company website reached from a source you trust, not a link supplied in the message.",
                      "Do not pay fees or share banking credentials to apply for or accept a job.",
                      "Contact the employer using independently published contact details before sharing sensitive documents."]
    return {"risk_score": score_value, "risk_category": category, "confidence": round(min(.85, coverage * .55 + (.25 if external else .05)), 2),
            "evidence_coverage": coverage, "summary": summary, "recommendations": recommendations,
            "unique_findings": [item.model_dump(mode="json") for item in findings_by_key.values()],
            "score_breakdown": score_breakdown, "evidence_count": len(evidence), "external_source_count": len(external)}
