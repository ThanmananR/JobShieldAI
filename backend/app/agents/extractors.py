import re
from urllib.parse import urlparse
from app.agents.types import EvidenceItem, Finding

PAYMENT_RE = re.compile(r"\b(application fee|interview fee|processing fee|registration fee|security deposit|refundable deposit|training fee|recruitment fee|placement fee|pay(?:ment)?\s+(?:a\s+)?(?:fee|deposit)|send\s+(?:money|payment))\b", re.I)
PAY_AMOUNT_RE = re.compile(r"\b(?:pay|send|transfer|remit)\s+(?:an?\s+)?(?:amount\s+of\s+)?(?:INR\s*|Rs\.?\s*|\u20b9\s*|\$\s*)\d[\d,]*(?:\.\d+)?(?:\s+to\s+(?:secure|confirm|reserve|process|apply|join))?", re.I)
URGENCY_RE = re.compile(r"\b(guaranteed job|100% placement|limited slots|offer expires today|no interview required|instant joining)\b", re.I)
NEGATED_PAYMENT_RE = re.compile(r"\b(?:no\s+(?:any\s+)?(?:(?:registration|application|processing|interview|training|security|recruitment|placement|refundable)\s+)?(?:fees?|deposits?|charges?|payments?)|(?:we|the\s+company|employer)\s+(?:do\s+not|don't|does\s+not|doesn't|never)\s+(?:charge|require)(?:\s+applicants?)?(?:\s+any)?|(?:registration|application|processing|interview|training|security|recruitment|placement|refundable)\s+(?:fees?|deposits?|charges?|payments?)\s+(?:(?:is|are)\s+)?(?:not\s+(?:required|necessary|charged)|waived)|(?:never|do\s+not|don't|does\s+not|doesn't|will\s+not|won't)\s+pay\s+(?:any\s+)?(?:money|fees?|deposits?|charges?))\b", re.I)
NO_FEE_STATEMENT_RE = re.compile(r"\b(?:no\s+(?:any\s+)?(?:(?:registration|application|processing|interview|training|security|recruitment|placement|refundable)\s+)?(?:fees?|deposits?|charges?|payments?)|(?:registration|application|processing|interview|training|security|recruitment|placement|refundable)\s+(?:fees?|deposits?|charges?|payments?)\s+(?:(?:is|are)\s+)?(?:not\s+(?:required|necessary|charged)|waived)|(?:we|the\s+company|employer)\s+(?:do\s+not|don't|does\s+not|doesn't|never)\s+charge\s+applicants?)\b", re.I)
NO_COMBINED_FEE_RE = re.compile(r"\bno\s+(?:(?:registration|application|processing|interview|training|security|recruitment|placement|refundable)\s+(?:or|and)\s+)*(?:registration|application|processing|interview|training|security|recruitment|placement|refundable)\s+(?:fees?|deposits?|charges?|payments?)\b", re.I)
EMAIL_RE = re.compile(r"\b[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}\b", re.I)
URL_RE = re.compile(r"https?://[^\s<>\"']+", re.I)
_CURRENCY = r"(?:INR\b|\u20b9|Rs\.?|USD\b|\$)"
_AMOUNT = r"\d[\d,]*(?:\.\d+)?"
SALARY_RE = re.compile(
    # A labelled amount is required. An unlabelled currency token in scraped
    # navigation/footer text must never become the job's salary.
    rf"(?:salary|compensation|pay|CTC|remuneration)[ \t]*(?:is|:|-)?[ \t]*"
    rf"({_CURRENCY}\s*{_AMOUNT}(?:\s*(?:-|\u2013|\u2014|to)\s*(?:{_CURRENCY}\s*)?{_AMOUNT})?"
    rf"(?:\s*(?:per\s+year|/year|annual|yearly|monthly|per\s+month|/month|LPA|per\s+annum))?)", re.I)
TITLE_RE = re.compile(r"(?:job\s+title|position|role|designation)\s*[:\-]\s*([^\n\r|,;]{2,100})", re.I)
COMPANY_RE = re.compile(r"(?:company|employer|organization)\s*(?:name)?\s*[:\-]\s*([^\n\r|,;]{2,120})", re.I)
LOCATION_RE = re.compile(r"(?:location|based\s+in|work\s+location)\s*[:\-]\s*([^\n\r|;]{2,120})", re.I)
_YEARS = r"\d+\s*(?:(?:-|to)\s*\d+)?\+?\s*(?:years?|yrs?)"
EXPERIENCE_RE = re.compile(
    rf"(?i)(?:(?:minimum|required|preferred|relevant)?\s*(?:work\s+)?experience(?:\s+requirement)?\s*[:\-]\s*({_YEARS})"
    rf"|\byears\s*[:\-]\s*({_YEARS})"
    rf"|\b({_YEARS})\s+of\s+(?:[A-Za-z][\w&./-]*\s+){{0,2}}experience\b)"
)
QUALIFICATION_RE = re.compile(r"(?:qualifications?|requirements?|must\s+have|education)\s*[:\-]\s*([^\n\r]{3,300})", re.I)
JOINING_RE = re.compile(r"(?:joining\s+date|start\s+date|joining)\s*[:\-]\s*([^\n\r|;]{2,100})", re.I)
CANDIDATE_RE = re.compile(r"(?:candidate|employee|applicant)\s+name\s*[:\-]\s*([^\n\r|,;]{2,120})", re.I)
REPORTING_RE = re.compile(r"(?:reporting\s+to|reports\s+to|manager)\s*[:\-]\s*([^\n\r|;]{2,120})", re.I)
TERMS_RE = re.compile(r"(?:employment\s+terms?|terms\s+of\s+employment|contract\s+terms?)\s*[:\-]\s*([^\n\r]{3,500})", re.I)
WORK_MODE_RE = re.compile(r"(?:work\s+mode|work\s+type|workplace|work\s+arrangement)\s*[:\-]\s*([^\n\r|;]{2,100})", re.I)
SKILLS_RE = re.compile(r"(?:required\s+skills|technical\s+skills|skills)\s*[:\-]\s*([^\n\r]{3,500})", re.I)
APPLICATION_RE = re.compile(r"(?:how\s+to\s+apply|application\s+method|apply\s+(?:at|via|through))\s*[:\-]?\s*([^\n\r]{3,300})", re.I)
RECRUITER_NAME_RE = re.compile(r"(?:recruiter|contact\s+person|hiring\s+manager)\s*(?:name)?\s*[:\-]\s*([^\n\r|,;]{2,120})", re.I)
PHONE_RE = re.compile(r"(?:phone|mobile|contact\s+number|telephone)\s*[:\-]?\s*(\+?\d[\d ()\-]{7,20}\d)", re.I)
OFFICIAL_SITE_RE = re.compile(r"(?:official\s+(?:company\s+)?website|company\s+website|careers\s+page|website)\s*[:\-]\s*(https?://[^\s<>\"']+)", re.I)
JOB_ID_RE = re.compile(r"(?:job\s*(?:id|reference)|requisition\s*(?:id|number)|vacancy\s*(?:id|number))\s*[:#\-]\s*[\W_]*?([A-Z0-9][A-Z0-9_-]{1,63})(?=$|[\s|,;])", re.I)
JOB_TYPE_RE = re.compile(r"(?:job\s+type|employment\s+type|internship\s+type)\s*[:\-]\s*([^\n\r|,;]{2,100})", re.I)
PREFERRED_SKILLS_RE = re.compile(r"preferred\s+skills\s*[:\-]\s*([^\n\r]{3,500})", re.I)
RESPONSIBILITIES_RE = re.compile(r"(?:responsibilities|key\s+responsibilities|what\s+you(?:'|’)ll\s+do)\s*[:\-]\s*([^\n\r]{3,500})", re.I)
DESCRIPTION_RE = re.compile(r"(?:job\s+description|description)\s*[:\-]\s*(.+?)(?=\n\s*(?:company|job\s+title|position|salary|qualifications?|requirements?|location)\s*:|\Z)", re.I | re.S)
STIPEND_RE = re.compile(r"(?:stipend|internship\s+pay|internship\s+compensation|compensation)\s*[:\-]\s*([^\n\r]{2,200})", re.I)
DURATION_RE = re.compile(r"(?:internship\s+)?duration\s*[:\-]\s*([^\n\r.;]{2,120})", re.I)
ELIGIBILITY_RE = re.compile(r"(?:eligibility|eligible\s+candidates|who\s+can\s+apply)\s*[:\-]\s*([^\n\r]{3,300})", re.I)
PERSONAL_DOMAINS = {"gmail.com", "yahoo.com", "outlook.com", "hotmail.com", "icloud.com", "protonmail.com"}
CLAUSE_BOUNDARY_RE = re.compile(r"(?<![Rr][Ss])[.!?;]|\n|\b(?:but|however|except|instead|yet)\b", re.I)


def _match(text: str, pattern: re.Pattern) -> tuple[str, str] | None:
    found = pattern.search(text)
    if not found:
        return None
    value = next((group for group in found.groups() if group is not None), "")
    return (value.strip(), found.group(0))


_MISSING_VALUE_RE = re.compile(r"^(?:not\s+(?:specified|provided|available|stated)(?:\s+in\b.*)?|n/?a|none|null|unknown)?\.?$", re.I)


def normalize_field_value(value):
    """Trim extraction markup and turn explicit missing-value labels into None."""
    if not isinstance(value, str):
        return value
    normalized = value.strip().strip("*`_ ").strip()
    return None if not normalized or _MISSING_VALUE_RE.fullmatch(normalized) else normalized


def _payment_is_negated(text: str, match: re.Match, boundaries: list[int] | None = None) -> bool:
    if boundaries is None:
        boundaries = [0, *(item.end() for item in CLAUSE_BOUNDARY_RE.finditer(text))]
    start = max((point for point in boundaries if point <= match.start()), default=0)
    clause_start = max(start, match.start() - 120)
    clause = text[clause_start:match.end()]
    prefix = text[clause_start:match.start()]
    suffix = text[match.end():min(len(text), match.end() + 50)]
    return bool(NEGATED_PAYMENT_RE.search(clause)
                or re.search(r"\b(?:is|are)\s+not\s+(?:required|necessary|charged)\b", suffix, re.I)
                or re.search(r"\b(?:we|the\s+company|employer)\s+(?:do\s+not|don't|does\s+not|doesn't|never)\s+(?:charge|require)\b", prefix, re.I))


def _sentence_for_span(text: str, start: int, end: int) -> str:
    boundaries = list(CLAUSE_BOUNDARY_RE.finditer(text))
    before = [item.end() for item in boundaries if item.end() <= start]
    following = next((item for item in boundaries if item.start() >= end), None)
    left = max(before, default=0)
    right = (following.end() if following and following.group() in {".", "!", "?", ";"} else following.start()) if following else min(len(text), end + 180)
    return text[left:right].strip()[:500]


def classify_payment(text: str) -> tuple[str, str | None]:
    """Classify candidate-paid recruitment costs using obligation context."""
    not_stated = re.search(r"\b(?:no\s+payment\s+information\s+is\s+available|payment\s+(?:information|details?)\s+(?:is\s+)?(?:not\s+available|not\s+provided)|(?:application|registration|interview|training|processing)?\s*fee\s*[:\-]?\s*(?:not\s+specified|not\s+stated|not\s+available|unspecified|unknown))\b", text, re.I)
    no_fee = NO_COMBINED_FEE_RE.search(text) or NO_FEE_STATEMENT_RE.search(text)

    ambiguous_quotes = []
    demand_quotes = []
    boundaries = [0, *(item.end() for item in CLAUSE_BOUNDARY_RE.finditer(text))]
    for match in PAYMENT_RE.finditer(text):
        clause_start = max((point for point in boundaries if point <= match.start()), default=0)
        clause_end_options = [point for point in boundaries if point >= match.end()]
        clause_end = min(clause_end_options) if clause_end_options else len(text)
        clause = text[clause_start:clause_end]
        if _payment_is_negated(text, match, boundaries):
            continue
        if re.search(r"\b(?:may|might|could|possibly|potentially|subject\s+to|if\s+applicable|unclear|uncertain)\b", clause, re.I):
            ambiguous_quotes.append(clause.strip()[:500])
            continue
        has_amount = bool(re.search(r"(?:INR\s*|Rs\.?\s*|\u20b9\s*|\$\s*)\d[\d,]*(?:\.\d+)?", clause, re.I))
        has_obligation = bool(re.search(r"\b(?:must|shall|required|pay|submit|send|transfer|remit|charge[sd]?)\b", clause, re.I))
        if has_amount or has_obligation:
            demand_quotes.append(clause.strip()[:500])

    for match in PAY_AMOUNT_RE.finditer(text):
        quote = _sentence_for_span(text, match.start(), match.end())
        if not re.search(r"\b(?:may|might|could|possibly|potentially)\b", quote, re.I):
            demand_quotes.append(quote)
        else:
            ambiguous_quotes.append(quote)

    if demand_quotes:
        return "demand_detected", " | ".join(dict.fromkeys(demand_quotes))[:1000]
    if ambiguous_quotes:
        return "ambiguous", " | ".join(dict.fromkeys(ambiguous_quotes))[:1000]
    if not_stated:
        return "not_stated", _sentence_for_span(text, not_stated.start(), not_stated.end())
    if no_fee:
        return "no_payment_required", _sentence_for_span(text, no_fee.start(), no_fee.end())
    return "not_stated", None


def classify_compensation(text: str) -> tuple[str, str | None]:
    unpaid = re.search(r"\b(?:unpaid\s+(?:internship|position|role)|no\s+(?:stipend|salary|compensation)\s+(?:will\s+be\s+)?(?:provided|paid|offered)|(?:stipend|salary|compensation)\s*[:\-]?\s*(?:none|not\s+provided|unpaid))\b", text, re.I)
    if unpaid:
        return "unpaid_explicit", _sentence_for_span(text, unpaid.start(), unpaid.end())
    paid_undisclosed = re.search(
        r"\b(?:paid\s+(?:internship|opportunity|role|position)|internship\s+is\s+(?:a\s+)?paid\s+(?:opportunity|role|position))\b.{0,180}\b(?:exact\s+)?(?:stipend|salary|compensation)?\s*(?:amount\s*)?(?:not\s+specified|not\s+stated|undisclosed|not\s+mentioned)\b",
        text, re.I | re.S)
    if paid_undisclosed:
        return "paid_amount_undisclosed", _sentence_for_span(text, paid_undisclosed.start(), paid_undisclosed.end())
    match = STIPEND_RE.search(text)
    quote = _sentence_for_span(text, match.start(), match.end(1)) if match else None
    value = match.group(1).strip() if match else ""
    if match and re.search(r"\b(?:not\s+specified|not\s+stated|undisclosed|not\s+mentioned|unknown)\b", value, re.I):
        return "stipend_undisclosed", quote
    comp_text = value or text
    if re.search(r"\b(?:stipend|payment|compensation|pay)\b", comp_text, re.I) and re.search(r"\b(?:may|might|could|possibly|potentially|unclear|uncertain)\b", comp_text, re.I) and re.search(r"\bperformance\b", comp_text, re.I):
        return "payment_conditions_unclear", quote or _sentence_for_span(text, 0, min(len(text), 120))
    if re.search(r"\bdepending\s+on\s+performance\b", comp_text, re.I):
        return "payment_conditions_unclear", quote or _sentence_for_span(text, 0, min(len(text), 120))
    if re.search(r"\b(?:performance[\s-]+based|depend(?:s|ing)?\s+on\s+performance|based\s+on\s+performance)\b", comp_text, re.I):
        if re.search(r"\b(?:may|might|could|subject\s+to|unclear|uncertain|not\s+guaranteed)\b", comp_text, re.I):
            return "payment_conditions_unclear", quote or _sentence_for_span(text, 0, min(len(text), 120))
        return "paid_performance_based", quote or _sentence_for_span(text, 0, min(len(text), 120))
    if match and re.search(r"(?:INR\s*|Rs\.?\s*|\u20b9\s*|\$\s*)\d[\d,]*(?:\.\d+)?", value, re.I):
        return "paid_fixed", quote
    if match:
        return "payment_conditions_unclear", quote
    if re.search(r"\b(?:performance[\s-]+based|depend(?:s|ing)?\s+on\s+performance)\b", text, re.I):
        return "paid_performance_based", _sentence_for_span(text, 0, len(text))
    return "not_stated", None


_SKILL_SECTION_BOUNDARY_RE = re.compile(
    r"(?im)^\s*(?:preferred\s+skills|required\s+skills|responsibilities|key\s+responsibilities|"
    r"company(?:\s+name)?|job\s+title|position|salary|stipend|location|experience|job\s+id|"
    r"qualifications?|eligibility|duration|internship\s+duration|recruiter(?:\s+name)?|"
    r"application\s+fee|official\s+website|work\s+mode)\s*[:\-]"
)


def _skill_section(text: str, preferred: bool = False) -> tuple[str, str] | None:
    labels = r"preferred\s+skills" if preferred else r"required\s+skills|technical\s+skills|skills"
    match = re.search(rf"(?im)^\s*({labels})\s*[:\-]\s*", text)
    if not match:
        return None
    boundary = _SKILL_SECTION_BOUNDARY_RE.search(text, match.end())
    end = boundary.start() if boundary else len(text)
    raw = text[match.end():end].strip()
    if not raw:
        return None
    lines = [re.sub(r"^\s*(?:[-*â€¢]|\d+[.)])\s*", "", line).strip()
             for line in raw.splitlines()]
    value = " | ".join(line for line in lines if line)
    return (value, text[match.start():end].strip()) if value else None


def extract_job_fields(text: str) -> tuple[dict, list[EvidenceItem]]:
    fields, evidence = {}, []
    for key, pattern in (("company_name", COMPANY_RE), ("job_title", TITLE_RE), ("salary", SALARY_RE),
                         ("location", LOCATION_RE), ("experience", EXPERIENCE_RE),
                         ("qualifications", QUALIFICATION_RE), ("joining_date", JOINING_RE),
                         ("candidate_name", CANDIDATE_RE), ("reporting_information", REPORTING_RE),
                         ("employment_terms", TERMS_RE), ("work_mode", WORK_MODE_RE),
                         ("application_method", APPLICATION_RE),
                         ("recruiter_name", RECRUITER_NAME_RE), ("recruiter_phone", PHONE_RE),
                         ("official_website", OFFICIAL_SITE_RE), ("job_id", JOB_ID_RE), ("job_type", JOB_TYPE_RE),
                         ("responsibilities", RESPONSIBILITIES_RE),
                         ("job_description", DESCRIPTION_RE),
                         ("stipend", STIPEND_RE), ("internship_duration", DURATION_RE),
                         ("eligibility", ELIGIBILITY_RE)):
        found = _match(text, pattern)
        if found:
            value, quote = found
            value = normalize_field_value(value)
            if value is None:
                continue
            fields[key] = value[:300]
            evidence.append(EvidenceItem(evidence_type="submitted_content", statement=f"Extracted {key.replace('_', ' ')} from the submitted content.", source_title="User submission", source_excerpt=quote))
    for key, preferred in (("required_skills", False), ("preferred_skills", True)):
        found = _skill_section(text, preferred)
        if found:
            value, quote = found
            fields[key] = value[:1500]
            evidence.append(EvidenceItem(evidence_type="submitted_content", statement=f"Extracted {key.replace('_', ' ')} from the submitted content.", source_title="User submission", source_excerpt=quote[:5000]))
    emails = list(dict.fromkeys(EMAIL_RE.findall(text)))
    if emails:
        fields["recruitment_emails"] = emails
        for email in emails:
            evidence.append(EvidenceItem(evidence_type="submitted_content", statement="Email address extracted from the submitted text; ownership and recruitment authority are not verified.", source_title="User submission", source_excerpt=email))
    salary = fields.get("salary", "").lower()
    if not salary:
        fields["salary_status"] = "undisclosed"
        fields["salary_period"] = "undisclosed"
    else:
        fields["salary_status"] = "stated"
        fields["salary_period"] = "monthly" if any(term in salary for term in ("monthly", "per month", "/month")) else "annual" if any(term in salary for term in ("lpa", "per annum", "per year", "/year", "annual", "yearly")) else "not specified"
        if "ctc" in text.lower():
            fields["salary_basis"] = "CTC stated in submission"
    fields["payment_status"], payment_quote = classify_payment(text)
    if payment_quote:
        fields["payment_status_evidence"] = payment_quote
        evidence.append(EvidenceItem(evidence_type="submitted_content", statement=f"Application payment classification: {fields['payment_status']}.", source_title="User submission", source_excerpt=payment_quote))
    fields["compensation_status"], compensation_quote = classify_compensation(text)
    fields["stipend_status"] = fields["compensation_status"]
    if compensation_quote:
        fields["compensation_evidence"] = compensation_quote
        evidence.append(EvidenceItem(evidence_type="submitted_content", statement=f"Compensation classification: {fields['compensation_status']}; original wording retained.", source_title="User submission", source_excerpt=compensation_quote))
    return fields, evidence


def job_red_flags(text: str) -> list[Finding]:
    findings = []
    payment_status, payment_quote = classify_payment(text)
    if payment_status == "demand_detected":
        by_payment_type = {}
        for match in PAYMENT_RE.finditer(text):
            if _payment_is_negated(text, match):
                continue
            clause = _sentence_for_span(text, match.start(), match.end())
            if re.search(r"\b(?:must|shall|required|pay|submit|send|transfer|remit|charged?)\b", clause, re.I) or re.search(r"(?:INR\s*|Rs\.?\s*|\u20b9\s*|\$\s*)\d", clause, re.I):
                by_payment_type.setdefault(match.group(1).lower(), []).append(clause)
        terms = [(term, " | ".join(dict.fromkeys(quotes))) for term, quotes in by_payment_type.items()]
        if not terms and payment_quote:
            terms = [("candidate payment", payment_quote)]
        for index, (term, quote) in enumerate(terms):
            suffix = f" ({term})" if len(terms) > 1 and index else ""
            findings.append(Finding(label=f"Recruitment payment request{suffix}", detail="The text describes a candidate payment demand. Verify independently before paying; this signal is not proof of fraud.", severity="high", evidence=quote))
    for match in URGENCY_RE.finditer(text):
        findings.append(Finding(label="Pressure or unrealistic promise", detail="The text contains high-pressure or guaranteed-placement language. This is a signal to verify independently, not proof of fraud.", severity="medium", evidence=_sentence_for_span(text, match.start(), match.end())))
    return findings


def parse_url(value: str) -> dict:
    try:
        parsed = urlparse(value)
        host = (parsed.hostname or "").lower().rstrip(".")
        if not host or parsed.scheme not in {"http", "https"}:
            return {}
        return {"scheme": parsed.scheme, "hostname": host, "port": parsed.port, "path": parsed.path[:500]}
    except ValueError:
        return {}


def find_urls(text: str) -> list[str]:
    return [match.group(0).rstrip(".,);]") for match in URL_RE.finditer(text)][:5]


def recruiter_findings(text: str, company_domain: str | None = None) -> tuple[list[Finding], list[EvidenceItem], list[str]]:
    findings, evidence, emails = [], [], EMAIL_RE.findall(text)
    company_domain = (company_domain or "").lower().removeprefix("www.")
    for email in dict.fromkeys(emails):
        domain = email.rsplit("@", 1)[1].lower()
        evidence.append(EvidenceItem(evidence_type="submitted_content", statement="Recruiter contact email was present in the submitted content; ownership has not been independently verified.", source_title="User submission", source_excerpt=email))
        if domain in PERSONAL_DOMAINS:
            findings.append(Finding(label="Personal email domain", detail="The recruiter contact uses a consumer email provider. This is not proof of impersonation; compare it with the employer's official contact channels.", severity="low", evidence=email))
        elif company_domain and domain != company_domain and not domain.endswith("." + company_domain):
            findings.append(Finding(label="Recruiter and company domains differ", detail="The submitted recruiter email domain differs from the job URL domain. Organizations may use separate email domains, so verify through an independently sourced company channel.", severity="medium", evidence=email))
    return findings, evidence, list(dict.fromkeys(emails))


def offer_findings(text: str) -> tuple[dict, list[Finding], list[EvidenceItem]]:
    fields, evidence = extract_job_fields(text)
    findings = job_red_flags(text)
    return fields, findings, evidence
