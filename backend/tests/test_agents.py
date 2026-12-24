import asyncio
import gzip
from io import BytesIO
import pytest
from PIL import Image
import pymupdf
from app.agents.extractors import classify_compensation, classify_payment, extract_job_fields, job_red_flags, recruiter_findings
from app.agents.research import analyze_job_listing, classify_public_source, public_relevance
from app.agents.types import EvidenceItem
from app.agents.llm import assess_with_llm
from app.agents.specialists import company_verification, job_analysis, offer_letter_analysis, risk_assessment
from app.agents.graph import select_agents
from app.services.extraction import extract_image_text, extract_pdf_text, tesseract_available


def test_currency_and_recruitment_details_are_preserved_in_sample_one():
    original = ("Company: Nila Technologies\nJob title: Support Associate\nSalary: ₹25,000 per month\n"
                "Qualifications: Any bachelor's degree\nRegistration fee: ₹500\nContact: hiring@nila.example\n"
                "Job Description: Provide customer support and prepare weekly reports.")
    fields, evidence = extract_job_fields(original)
    assert fields["salary_period"] == "monthly"
    assert original.startswith("Company: Nila Technologies")
    assert fields["company_name"] == "Nila Technologies"
    assert fields["salary"] == "₹25,000 per month"
    assert fields["qualifications"] == "Any bachelor's degree"
    assert fields["recruitment_emails"] == ["hiring@nila.example"]
    assert "Provide customer support" in fields["job_description"]
    assert any(item.label == "Recruitment payment request" and "Registration fee: ₹500" in item.evidence for item in job_red_flags(original))
    assert "₹25,000" in original and "₹725,000" not in original
    assert any(item.source_excerpt == "Salary: ₹25,000 per month" for item in evidence)


def test_currency_range_and_security_deposit_are_preserved_in_sample_two():
    original = ("Employer: Coromandel Analytics\nPosition: Data Engineer\nCompensation: ₹45,000–₹75,000 per month\n"
                "Requirements: Python, SQL, and a bachelor's degree\nSecurity deposit required before joining.\n"
                "Recruitment email: careers@coromandel.example")
    fields, _ = extract_job_fields(original)
    assert fields["salary_period"] == "monthly"
    assert fields["company_name"] == "Coromandel Analytics"
    assert fields["job_title"] == "Data Engineer"
    assert fields["salary"] == "₹45,000–₹75,000 per month"
    assert fields["qualifications"] == "Python, SQL, and a bachelor's degree"
    assert fields["recruitment_emails"] == ["careers@coromandel.example"]
    assert any(item.label == "Recruitment payment request" and "Security deposit required" in item.evidence for item in job_red_flags(original))


def test_safe_url_fetch_blocks_loopback_and_private_addresses():
    from app.services.safe_fetch import fetch_public_page
    result = fetch_public_page("http://127.0.0.1/admin")
    assert result["status"] == "unavailable"
    assert "blocked" in result["error"].lower()


def test_public_page_decoder_handles_compression_and_rejects_binary_text():
    from app.services.safe_fetch import _decode_response
    assert _decode_response(gzip.compress(b"<html><p>Readable company page</p></html>"), "gzip", "utf-8") == "<html><p>Readable company page</p></html>"
    with pytest.raises(ValueError, match="binary data"):
        _decode_response(b"\x00\x01\xff", "identity", "utf-8")


def test_extracts_fields_with_source_quotes():
    text = "Company: Acme Works\nJob title: Data Analyst\nSalary: ₹ 12 LPA\nLocation: Pune"
    fields, evidence = extract_job_fields(text)
    assert fields["company_name"] == "Acme Works"
    assert fields["job_title"] == "Data Analyst"
    assert any(item.source_excerpt == "Company: Acme Works" for item in evidence)


def test_payment_request_is_a_cited_indicator():
    text = "Pay a processing fee before your interview."
    findings = job_red_flags(text)
    assert findings
    assert findings[0].severity == "high"
    assert findings[0].evidence == "Pay a processing fee before your interview."


def test_negated_payment_mentions_are_not_fraud_indicators():
    text = "No registration fee. We do not charge applicants. Never pay money to recruiters."
    assert not any(item.label == "Recruitment payment request" for item in job_red_flags(text))
    mixed = "No registration fee, but a refundable security deposit is required before joining."
    findings = [item for item in job_red_flags(mixed) if item.label == "Recruitment payment request"]
    assert len(findings) == 1
    assert "refundable security deposit is required" in findings[0].evidence.lower()
    for text in ("Registration fee is not required.", "We don't require any registration fee."):
        assert not any(item.label == "Recruitment payment request" for item in job_red_flags(text))


def test_salary_range_is_not_flagged_as_an_anomalous_large_value():
    text = "Salary: INR 25,000 - INR 35,000 per month"
    fields, _ = extract_job_fields(text)
    assert fields["salary"] == "INR 25,000 - INR 35,000 per month"
    assert not any("salary" in item.label.lower() for item in job_red_flags(text))


def test_unlabelled_scraped_currency_does_not_become_salary_or_recruiter_name():
    text = ("Company: Amazon\nJob title: Software Intern\n"
            "Compensation:\nInternship is a paid opportunity.\n"
            "Exact stipend amount: Not specified.\nRecruiter Name: Not specified.\n"
            "4\nhttps://atoz.amazon/en-gb/jobs/job/10541345")
    fields, _ = extract_job_fields(text)
    assert "salary" not in fields
    assert fields["salary_status"] == "undisclosed"
    assert "recruiter_name" not in fields
    assert fields["compensation_status"] == "paid_amount_undisclosed"


def _listing(source_title, company, role, job_id, location="India", url=None):
    url = url or f"https://jobs.example/jobs/{job_id}"
    item = EvidenceItem(evidence_type="public_search",
        statement="Source category: Possible official careers source; ownership not authenticated. Relevance: High relevance (0.95). Retrieved at 2026-12-23T12:00:00+00:00.",
        source_title=source_title, source_url=url,
        source_excerpt=f"Company: {company}\nJob Title: {role}\nJob ID: {job_id}\nLocation: {location}")
    return analyze_job_listing(item, {"company_name":"Amazon", "job_title":"Software Development Engineer (SDE) Intern",
                                      "job_id":"10541345", "location":"India"})


def test_exact_submitted_job_id_company_role_and_location_match():
    result = _listing("Software Development Engineer Intern - Job ID: 10541345 | Amazon.jobs",
                      "Amazon", "Software Development Engineer (SDE) Intern", "10541345")
    assert result["exact_match_status"] == "exact_match"
    assert result["direct_verification_evidence"] is True
    assert result["job_id"] == result["submitted_job_id"] == "10541345"
    assert result["location_compatible"] is True
    assert result["source_url"] and result["source_category"].startswith("Possible official")
    assert result["retrieved_at"] == "2026-12-23T12:00:00+00:00"


def test_different_job_id_at_same_company_is_related_not_direct_evidence():
    result = _listing("Software Development Engineer Intern - Job ID: 10590270 | Amazon.jobs",
                      "Amazon", "Software Development Engineer Intern", "10590270")
    assert result["exact_match_status"] == "mismatch"
    assert result["relationship"] == "related_but_different_listing"
    assert result["direct_verification_evidence"] is False
    assert "10590270" in result["explanation"] and "10541345" in result["explanation"]


def test_different_job_id_with_same_title_is_not_an_exact_match():
    result = _listing("Software Development Engineer (SDE) Intern - Job ID: 10590270 | Amazon.jobs",
                      "Amazon", "Software Development Engineer (SDE) Intern", "10590270")
    assert result["role_compatible"] is True
    assert result["exact_match_status"] == "mismatch"
    assert result["direct_verification_evidence"] is False


def test_matching_job_id_under_an_unrelated_company_is_rejected():
    result = _listing("Software Development Engineer Intern - Job ID: 10541345 | Example Careers",
                      "Example Careers", "Software Development Engineer Intern", "10541345")
    assert result["company_match"] is False
    assert result["exact_match_status"] == "mismatch"
    assert result["direct_verification_evidence"] is False


def test_experience_requires_an_explicit_role_requirement():
    unrelated = "Graduation year: 2027\nInternship Duration: 6 months\nA program served workers with 1+ years in a different role."
    explicit = "Experience: 1+ years."
    assert "experience" not in extract_job_fields(unrelated)[0]
    assert extract_job_fields(explicit)[0]["experience"] == "1+ years"


def test_labeled_years_band_is_extracted_but_posting_date_is_not_experience():
    fields, evidence = extract_job_fields("Job Title: Software Developer Engineer\nPosted: 2026-12-05\nYears: 0 to 2+ years")
    assert fields["experience"] == "0 to 2+ years"
    experience_evidence = next(item for item in evidence if "experience" in item.statement.lower())
    assert "Years: 0 to 2+ years" in (experience_evidence.source_excerpt or "")
    unrelated, _ = extract_job_fields("Posted: 2026-12-05\nGraduation year: 2026\nInternship duration: 6 months")
    assert unrelated.get("experience") is None
    age_requirement, _ = extract_job_fields("You must be 18 years of age or older. Preferred qualifications Experience")
    assert age_requirement.get("experience") is None
    detailed = extract_job_fields("Required Qualifications\n3+ years of software development experience, including Java.")[0]
    assert detailed["experience"] == "3+ years"


def test_job_id_parser_strips_decorative_glyphs_and_does_not_consume_location():
    fields, evidence = extract_job_fields("Job ID: \U0001F4CC 10541345 | Location: India")
    assert fields["job_id"] == "10541345"
    assert fields["location"] == "India"
    assert any("10541345" in item.source_excerpt for item in evidence)


def test_required_and_preferred_skills_keep_all_explicit_bullets_separate():
    text = """Required Skills:
- Python
- FastAPI
- PostgreSQL
Preferred Skills:
- AWS
- Docker
Responsibilities: Build APIs"""
    fields, evidence = extract_job_fields(text)
    assert fields["required_skills"] == "Python | FastAPI | PostgreSQL"
    assert fields["preferred_skills"] == "AWS | Docker"
    assert any("PostgreSQL" in item.source_excerpt for item in evidence)
    assert any("Docker" in item.source_excerpt for item in evidence)


def test_generic_recruitment_safety_warning_is_context_only():
    text = "Stay safe and know the signs of recruitment fraud."
    assert job_red_flags(text) == []


def test_recruiter_placeholders_are_missing_and_search_titles_are_not_names():
    from app.agents.specialists import recruiter_verification
    text = "Company: Amazon\nRecruiter Name: Not specified.\nRecruitment Email: N/A\nRecruiter Phone: None"
    fields, _ = extract_job_fields(text)
    assert "recruiter_name" not in fields
    assert not fields.get("recruitment_emails")
    source = EvidenceItem(evidence_type="public_search", statement="Relevant public research source; unverified.",
        source_title="Amazon Recruitment Hiring Freshers for Software Development Engineer Intern",
        source_url="https://jobs.example/amazon", source_excerpt="Job ID: 10590270. No recruiter contact details.")
    result = recruiter_verification({"content":text, "research_evidence":[source]})
    assert result.status == "skipped"
    assert result.metadata["recruiter_name"] is None
    assert "not provided" in result.summary.lower()


def test_recruiter_contact_discovered_through_research_records_its_source():
    from app.agents.specialists import recruiter_verification
    source = EvidenceItem(evidence_type="public_search", statement="Third-party recruitment source; unverified.",
        source_title="Amazon SDE Internship recruitment page", source_url="https://jobs.example/amazon",
        source_excerpt="Recruitment Email: campus@amazon.example")
    result = recruiter_verification({"content":"Company: Amazon\nRecruiter Name: Not specified.\nRecruitment Email: Not specified.",
                                     "research_evidence":[source]})
    assert result.status == "completed"
    assert result.metadata["recruiter_emails"] == ["campus@amazon.example"]
    assert "public_research" in result.metadata["contact_sources"]


def test_payment_status_distinguishes_demand_no_fee_ambiguous_and_absent():
    def status(text):
        return extract_job_fields(text)[0]["payment_status"]

    assert status("Application Fee: Not specified.") == "not_stated"
    assert status("No payment information is available.") == "not_stated"
    assert status("No application fee.") == "no_payment_required"
    assert status("There is no registration or application fee.") == "no_payment_required"
    assert status("Candidates must pay an application fee of Rs. 500.") == "demand_detected"
    assert status("Pay a refundable security deposit before joining.") == "demand_detected"
    assert status("Pay Rs. 2,000 to secure your internship.") == "demand_detected"
    assert status("A training fee may apply.") == "ambiguous"
    assert status("Interview details will be shared by email.") == "not_stated"
    assert not job_red_flags("Application Fee: Not specified.")
    assert len(job_red_flags("Candidates must pay an application fee of Rs. 500. Pay Rs. 2,000 to secure your internship.")) == 1
    repeated = job_red_flags("Registration fee of Rs. 500 is required. Registration fee of Rs. 500 is also listed in the FAQ.")
    assert len(repeated) == 1
    independent = job_red_flags("A registration fee and a security deposit are both required before joining.")
    assert len(independent) == 2


def test_compensation_classification_preserves_undisclosed_and_performance_conditions():
    cases = {
        "Stipend: Not specified.": "stipend_undisclosed",
        "Internship is a paid opportunity. Exact stipend amount: Not specified.": "paid_amount_undisclosed",
        "Unpaid internship.": "unpaid_explicit",
        "No stipend will be provided.": "unpaid_explicit",
        "Stipend: Rs. 10,000 per month.": "paid_fixed",
        "Stipend: Performance-based, paid at the end.": "paid_performance_based",
        "Payment depends on performance.": "paid_performance_based",
        "Stipend depends on performance and is paid after evaluation.": "paid_performance_based",
        "Payment may depend on performance and remaining budget.": "payment_conditions_unclear",
        "Stipend may be provided depending on performance and project needs.": "payment_conditions_unclear",
        "This is an internship role.": "not_stated",
    }
    for text, expected in cases.items():
        status, quote = classify_compensation(text)
        assert status == expected, (text, status)
        if expected != "not_stated":
            assert quote and text.splitlines()[0].split(".")[0] in quote


def test_investigation_13_fixture_has_neutral_payment_and_stipend_statuses():
    fixture = "Company: Oasis Infobyte\nJob title: Java Development Intern\nDuration: 1 month\nApplication Fee: Not specified.\nStipend: Not specified."
    fields, _ = extract_job_fields(fixture)
    assert fields["payment_status"] == "not_stated"
    assert fields["compensation_status"] == "stipend_undisclosed"
    assert not job_red_flags(fixture)


def test_investigation_14_fixture_is_performance_paid_not_a_candidate_payment_demand():
    fixture = "Company: INVOLYNK\nJob title: Software Development Engineer (SDE) Intern\nDuration: 3–6 months\nStipend: Performance-based, paid at the end.\nApplication Fee: Not specified.\nWebsite: https://involynk.com"
    fields, _ = extract_job_fields(fixture)
    assert fields["payment_status"] == "not_stated"
    assert fields["compensation_status"] == "paid_performance_based"
    assert not job_red_flags(fixture)


def test_llm_cannot_reintroduce_neutral_fee_stipend_or_missing_website_flags(monkeypatch):
    from types import SimpleNamespace
    from app.agents import specialists
    text = "Company: Oasis Infobyte\nApplication Fee: Not specified.\nStipend: Not specified.\nOfficial Website: Not provided in this job description."
    assessment = SimpleNamespace(
        extracted_fields=[], summary="Review completed.",
        flags=[
            SimpleNamespace(label="Recruitment payment request", quote="Application Fee", description="Fee mentioned.", severity="high"),
            SimpleNamespace(label="Unpaid Internship", quote="Stipend: Not specified.", description="May be unpaid.", severity="medium"),
            SimpleNamespace(label="Missing Official Website", quote="Official Website: Not provided in this job description.", description="No website.", severity="low"),
        ])
    async def llm(*args, **kwargs): return assessment, "completed:gemini:test"
    monkeypatch.setattr(specialists, "assess_with_llm", llm)
    result = asyncio.run(job_analysis({"content":text, "llm_enabled":True}))
    assert result.findings == []
    assert result.metadata["extracted_fields"]["payment_status"] == "not_stated"
    assert result.metadata["extracted_fields"]["compensation_status"] == "stipend_undisclosed"


def test_llm_date_and_normal_schedule_flags_are_validated_against_evidence(monkeypatch):
    from types import SimpleNamespace
    from app.agents import specialists
    text = ("Posted: 2026-12-05\nDuring the internship, interns should have no conflicts including academic projects, classes or other internships.\n"
            "Amazon internships are full-time (40 hours/week) for 24 - 26 consecutive weeks.")
    assessment = SimpleNamespace(extracted_fields=[], summary="Reviewed.", flags=[
        SimpleNamespace(label="Future-dated posting", description="Posting date appears future.",
                        severity="medium", quote="Posted: 2026-12-05"),
        SimpleNamespace(label="Strict Commitment Requirement", description="The standard schedule may be difficult.",
                        severity="medium", quote="no conflicts including academic projects, classes or other internships."),
        SimpleNamespace(label="Full-time commitment requirement", description="The schedule may conflict with class.",
                        severity="medium", quote="Amazon internships are full-time (40 hours/week) for 24 - 26 consecutive weeks."),
    ])
    async def llm(*args, **kwargs): return assessment, "completed:gemini:test"
    monkeypatch.setattr(specialists, "assess_with_llm", llm)
    result = asyncio.run(specialists.job_analysis({"content":text, "llm_enabled":True}))
    assert result.findings == []


def test_llm_future_posting_date_flag_requires_a_future_posted_date(monkeypatch):
    from types import SimpleNamespace
    from app.agents import specialists
    text = "Posted: 2099-01-02\nJob Title: Engineer"
    assessment = SimpleNamespace(extracted_fields=[], summary="Reviewed.", flags=[
        SimpleNamespace(label="Future posting date", description="The published date is later than today.",
                        severity="medium", quote="Posted: 2099-01-02"),
    ])
    async def llm(*args, **kwargs): return assessment, "completed:gemini:test"
    monkeypatch.setattr(specialists, "assess_with_llm", llm)
    result = asyncio.run(specialists.job_analysis({"content":text, "llm_enabled":True}))
    assert any(item.label == "Future posting date" for item in result.findings)


def test_public_sources_are_classified_by_relevance_and_claimed_origin():
    assert classify_public_source("https://acme.example/careers", "Acme Careers", "Open engineering jobs", "Acme", "Engineer") .startswith("Possible official careers source")
    assert classify_public_source("https://linkedin.com/jobs/view/1", "Acme Engineer", "Acme role", "Acme", "Engineer").startswith("Third-party recruitment source")
    assert classify_public_source("https://news.example/story", "Weather forecast", "Rain expected today", "Acme", "Engineer").startswith("Unrelated result")
    assert classify_public_source("https://news.example/story", "Acme engineering role", "Public listing", "Acme", "Engineer").startswith("Unverified public claim")
    assert classify_public_source("https://oasisinfobyte.com", "Oasis Infobyte", "Oasis Infobyte company careers", "Oasis Infobyte", "Java Intern").startswith("Possible official company source")
    assert classify_public_source("https://interlynk.example/jobs", "Software engineering internship", "Hiring interns", "INVOLYNK", "Software Development Engineer").startswith("Unrelated result")
    assert classify_public_source("https://lynkglobal.example/careers", "Lynk Global careers", "Software engineering role", "INVOLYNK", "Software Development Engineer").startswith("Unrelated result")
    assert public_relevance("https://interlynk.example/jobs", "Software engineering internship", "Hiring interns", "INVOLYNK", "Software Development Engineer")[0] == "Unrelated"


def test_consumer_email_is_cautious_not_a_verdict():
    findings, evidence, emails = recruiter_findings("Contact hr.person@gmail.com for the role.", "acme.example")
    assert emails == ["hr.person@gmail.com"]
    assert findings[0].severity == "low"
    assert "not proof" in findings[0].detail
    assert evidence[0].source_excerpt == emails[0]


def test_offer_letter_compares_only_linked_submission():
    result = offer_letter_analysis({"content":"Offer Letter\nCompany: Example Ltd\nJob title: Designer",
        "input_type":"offer", "related_job_content":"Company: Example Limited\nJob title: Designer", "extracted_content":"Offer Letter"})
    assert any(item.label == "Company differs from linked job" for item in result.findings)
    assert result.metadata["job_comparison"] == "performed"


def test_risk_returns_insufficient_without_independent_evidence():
    result = risk_assessment({"job": {"agent_name":"Job Analysis Agent", "status":"completed", "summary":"Clear", "findings":[], "evidence":[]}}, "Role details")
    assert result["risk_category"] == "insufficient_evidence"
    assert result["risk_score"] is None
    assert "not a safety clearance" in result["summary"]


def test_pdf_text_extraction():
    document = pymupdf.open()
    page = document.new_page()
    page.insert_text((50, 50), "Company: Northwind Careers")
    contents = document.tobytes()
    document.close()
    assert "Company: Northwind Careers" in extract_pdf_text(contents)


def test_scanned_pdf_uses_bounded_ocr_fallback(monkeypatch):
    from app.services import extraction
    image = BytesIO(); Image.new("RGB", (180, 70), "white").save(image, format="PNG")
    document = pymupdf.open(); page = document.new_page(width=240, height=120)
    page.insert_image(page.rect, stream=image.getvalue())
    contents = document.tobytes(); document.close()
    monkeypatch.setattr(extraction.pytesseract, "image_to_string", lambda image, timeout: "Company: Scanned Employer")
    assert "Company: Scanned Employer" in extract_pdf_text(contents)


def test_real_tesseract_scanned_pdf_text_reaches_job_analysis():
    if not tesseract_available():
        pytest.skip("Tesseract is not installed")
    from PIL import ImageDraw, ImageFont
    image = Image.new("RGB", (1800, 500), "white")
    draw = ImageDraw.Draw(image)
    font_path = "C:/Windows/Fonts/arial.ttf"
    font = ImageFont.truetype(font_path, 78) if __import__("os").path.exists(font_path) else ImageFont.load_default()
    draw.text((60, 80), "Company: Cedar Ridge Robotics", fill="black", font=font)
    draw.text((60, 230), "Job title: Embedded Software Engineer", fill="black", font=font)
    raster = BytesIO(); image.save(raster, format="PNG")
    document = pymupdf.open(); page = document.new_page(width=900, height=250)
    page.insert_image(page.rect, stream=raster.getvalue())
    contents = document.tobytes(); document.close()
    extracted = extract_pdf_text(contents)
    result = asyncio.run(job_analysis({"content": extracted, "llm_enabled": False}))
    assert result.metadata["extracted_fields"]["company_name"] == "Cedar Ridge Robotics"
    assert result.metadata["extracted_fields"]["job_title"] == "Embedded Software Engineer"


def test_ocr_failure_is_explicit_when_tesseract_cannot_be_found(monkeypatch):
    from app.services import extraction
    image = BytesIO(); Image.new("RGB", (100, 40), "white").save(image, format="PNG")
    monkeypatch.setattr(extraction, "tesseract_executable", lambda: None)
    with pytest.raises(extraction.pytesseract.pytesseract.TesseractNotFoundError):
        extract_image_text(image.getvalue())


def test_image_ocr_uses_configured_tesseract_adapter(monkeypatch):
    from app.services import extraction
    contents = BytesIO()
    Image.new("RGB", (120, 40), "white").save(contents, format="PNG")
    monkeypatch.setattr(extraction.pytesseract, "image_to_string", lambda image, timeout: "Offer letter text")
    assert extract_image_text(contents.getvalue()) == "Offer letter text"


def test_llm_is_explicitly_disabled_without_provider_key(monkeypatch):
    from app.agents import llm
    monkeypatch.setattr(llm.settings, "llm_provider", "openai")
    monkeypatch.setattr(llm.settings, "openai_api_key", None)
    result, status = asyncio.run(assess_with_llm("Company: Example"))
    assert result is None
    assert status == "missing_api_key"


def test_investigation_worker_fails_closed_without_test_database_url(monkeypatch):
    from app.agents.runner import execute_investigation
    monkeypatch.setenv("PYTEST_CURRENT_TEST", "database-isolation-guard")
    monkeypatch.delenv("TEST_DATABASE_URL", raising=False)
    with pytest.raises(RuntimeError, match="test database isolation is not verified"):
        asyncio.run(execute_investigation(1))


def test_configuration_rejects_wildcard_cors_origins():
    from app.core.config import Settings
    with pytest.raises(ValueError, match="wildcard CORS is not allowed"):
        Settings(jwt_secret_key="test-only-secret-key-not-for-any-deployment-123456789", cors_origins="*")


def test_configuration_uses_installed_psycopg_driver_for_managed_postgres_urls():
    from app.core.config import Settings
    config = Settings(jwt_secret_key="test-only-secret-key-not-for-any-deployment-123456789",
                      database_url="postgresql://worker:private@db.example:5432/jobshield")
    assert config.database_url.startswith("postgresql+psycopg://")


def test_neon_database_url_uses_psycopg_and_requires_ssl():
    from sqlalchemy.engine import make_url
    from app.core.config import Settings
    config = Settings(jwt_secret_key="test-only-secret-key-not-for-any-deployment-123456789",
                      database_url="postgresql://worker:placeholder@ep-example-pooler.us-east-2.aws.neon.tech/jobshield")
    parsed = make_url(config.database_url)
    assert parsed.drivername == "postgresql+psycopg"
    assert parsed.query["sslmode"] == "require"


def test_neon_database_url_preserves_stricter_ssl_setting():
    from sqlalchemy.engine import make_url
    from app.core.config import Settings
    config = Settings(jwt_secret_key="test-only-secret-key-not-for-any-deployment-123456789",
                      database_url="postgresql://worker:placeholder@ep-example.neon.tech/jobshield?sslmode=verify-full")
    assert make_url(config.database_url).query["sslmode"] == "verify-full"


def test_neon_pooled_endpoint_uses_neon_pooler_without_local_pool():
    from sqlalchemy.pool import NullPool
    from app.database.session import engine_pool_options
    options = engine_pool_options("postgresql+psycopg://worker:placeholder@ep-example-pooler.us-east-2.aws.neon.tech/jobshield?sslmode=require")
    assert options["poolclass"] is NullPool
    assert options["pool_pre_ping"] is True


def test_non_neon_database_uses_small_bounded_sqlalchemy_pool():
    from app.database.session import engine_pool_options
    options = engine_pool_options("postgresql+psycopg://worker:placeholder@db.example:5432/jobshield")
    assert options["pool_size"] == 3
    assert options["max_overflow"] == 0


def test_company_name_without_url_routes_and_uses_tavily_leads(monkeypatch):
    from app.agents import specialists
    calls = []
    async def search(query, submitted_domain=None, company_name="", job_title=""):
        calls.append((query, submitted_domain, company_name, job_title))
        return [EvidenceItem(
            evidence_type="public_search", statement="Source category: Possible official company source; ownership not authenticated.",
            source_title="Oasis Infobyte", source_url="https://oasisinfobyte.example/about",
            source_excerpt="Company profile and careers information.", is_verified_fact=False)], "completed"
    monkeypatch.setattr(specialists, "search_public_evidence", search)
    monkeypatch.setattr(specialists, "fetch_public_page", lambda url: {"status":"unavailable", "final_url":url, "text":""})
    context = {"company_name":"Oasis Infobyte", "job_title":"Python Developer", "content":"Company: Oasis Infobyte\nJob title: Python Developer"}
    selected = select_agents(context)
    result = asyncio.run(company_verification(context))
    assert "Company Verification Agent" in selected
    assert "Web Research Agent" in selected
    assert len(calls) == 1
    assert "Oasis Infobyte" in calls[0][0] and "Python Developer" in calls[0][0]
    assert calls[0][2:] == ("Oasis Infobyte", "Python Developer")
    assert result.status == "completed"
    assert result.metadata["verification_status"] == "insufficient_evidence"
    assert result.metadata["relevant_source_count"] == 1
    assert all(not item.is_verified_fact for item in result.evidence)
    assert "Insufficient Evidence" in result.summary


def test_company_verification_uses_optional_supplied_url_without_tavily(monkeypatch):
    from app.agents import specialists
    async def unexpected_search(*args, **kwargs):
        raise AssertionError("Tavily should not replace supplied URL evidence")
    monkeypatch.setattr(specialists, "search_public_evidence", unexpected_search)
    context = {"company_name":"Oasis Infobyte", "job_title":"Python Developer",
        "company_website_url":"https://oasisinfobyte.example/careers",
        "url_page":{"status":"completed", "final_url":"https://oasisinfobyte.example/careers", "text":"Open roles and company information."}}
    result = asyncio.run(company_verification(context))
    assert result.status == "completed"
    assert result.metadata["domain"] == "oasisinfobyte.example"
    assert result.metadata["verification_status"] == "partially_verified"
    assert {item.evidence_type for item in result.evidence} >= {"domain_metadata", "public_page"}
    assert all(not item.is_verified_fact for item in result.evidence)


def test_company_verification_without_reliable_research_is_insufficient_not_failed(monkeypatch):
    from app.agents import specialists
    async def no_results(*args, **kwargs): return [], "no_results"
    monkeypatch.setattr(specialists, "search_public_evidence", no_results)
    result = asyncio.run(company_verification({"company_name":"Oasis Infobyte", "job_title":"Developer"}))
    assert result.status == "completed"
    assert result.metadata["verification_status"] == "insufficient_evidence"
    assert result.metadata["relevant_source_count"] == 0
    assert any("independently sourced contact" in item.detail for item in result.findings)


def test_company_discovered_website_is_fetched_but_ownership_stays_unverified(monkeypatch):
    from app.agents import specialists
    source = EvidenceItem(evidence_type="public_search", statement="Source category: Possible official company source; hostname/name match only, ownership not authenticated. Relevance: High relevance (0.95). Search result is unverified.", source_title="Involynk", source_url="https://involynk.com", source_excerpt="Company information and jobs.")
    monkeypatch.setattr(specialists, "fetch_public_page", lambda url: {"status":"completed", "final_url":url, "text":"Company information and careers."})
    result = asyncio.run(company_verification({"company_name":"INVOLYNK", "job_title":"SDE Intern", "research_evidence":[source], "research_was_attempted":True, "research_status":"completed"}))
    assert result.metadata["discovered_website"] == "https://involynk.com"
    assert result.metadata["website_display_status"] == "Website found – ownership not independently verified."
    assert result.metadata["website_ownership_status"] == "not_independently_verified"
    assert result.metadata["website_verification_status"] == "accessible"
    assert result.metadata["verification_outcome"] == "Partially Verified"
    assert all(not item.is_verified_fact for item in result.evidence)


def test_company_verification_uses_fetched_official_listing_for_exact_job_match():
    result = asyncio.run(company_verification({
        "input_type":"url", "url":"https://careers.oracle.com/en/sites/jobsearch/job/352946",
        "company_name":"Oracle", "job_title":"Software Developer Engineer", "job_id":"352946",
        "location":"BENGALURU, KARNATAKA, India", "research_was_attempted":True,
        "research_status":"completed", "research_evidence":[],
        "url_page":{"status":"completed", "final_url":"https://careers.oracle.com/en/sites/jobsearch/job/352946",
                    "text":"Company: Oracle\nJob Title: Software Developer Engineer\nJob ID: 352946\n"
                          "Location: BENGALURU, KARNATAKA, India\nYears: 0 to 2+ years\nJob Description: Implements distributed systems."},
    }))
    assert result.metadata["job_listing_verification_status"] == "exact_match_confirmed"
    assert result.metadata["job_listing_checks"][0]["job_id"] == "352946"
    assert result.metadata["job_listing_checks"][0]["direct_verification_evidence"] is True
    assert any(item.source_url == "https://careers.oracle.com/en/sites/jobsearch/job/352946" for item in result.evidence)


def test_unrelated_company_results_cannot_discover_or_support_company_verification():
    source = EvidenceItem(evidence_type="public_search", statement="Source category: Unrelated result; company identity tokens do not match. Relevance: Unrelated (0.05). Search result is unverified.", source_title="Interlynk", source_url="https://interlynk.example/jobs", source_excerpt="Software engineering jobs.")
    result = asyncio.run(company_verification({"company_name":"INVOLYNK", "research_evidence":[source], "research_was_attempted":True, "research_status":"completed"}))
    assert result.metadata["relevant_source_count"] == 0
    assert result.metadata["excluded_unrelated_result_count"] == 1
    assert result.metadata["discovered_website"] is None
    assert result.metadata["verification_outcome"] == "Insufficient Evidence"


def test_recruiter_agent_uses_contact_details_found_in_relevant_research():
    source = EvidenceItem(evidence_type="public_search", statement="Third-party recruitment source; employer relationship not authenticated. Relevance: Medium relevance (0.68).", source_title="INVOLYNK engineering internship", source_url="https://jobs.example/involynk", source_excerpt="Recruiting contact: careers@involynk.com. Phone: +1 415 555 0198.")
    from app.agents.specialists import recruiter_verification
    result = recruiter_verification({"content":"Company: INVOLYNK\nJob title: Software Development Engineer Intern", "company_website_url":"https://involynk.com", "research_evidence":[source]})
    assert result.status == "completed"
    assert result.metadata["recruiter_emails"] == ["careers@involynk.com"]
    assert result.metadata["recruiter_phones"] == ["+1 415 555 0198"]
    assert any(item.source_url == source.source_url for item in result.evidence)


def test_recruiter_agent_skips_only_after_relevant_research_finds_no_contact():
    from app.agents.specialists import recruiter_verification
    result = recruiter_verification({"content":"Company: Example Labs\nJob title: Analyst", "research_evidence":[]})
    assert result.status == "skipped"
    assert "relevant public research" in result.summary


def test_generic_company_accommodation_email_is_not_recruiter_contact():
    from app.agents.specialists import recruiter_verification
    source = EvidenceItem(evidence_type="public_search", statement="Possible official careers source; relevance: high.",
        source_title="Oracle Careers", source_url="https://careers.oracle.com/",
        source_excerpt="For applicants who need a reasonable accommodation, contact accommodation-request_mb@oracle.com.")
    result = recruiter_verification({"content":"Company: Oracle\nJob title: Software Engineer",
                                     "research_evidence":[source]})
    assert result.status == "skipped"
    assert result.metadata["recruiter_emails"] == []


def test_company_name_routes_to_web_research_and_recruiter_after_research():
    selected = select_agents({"content":"Company: INVOLYNK\nJob title: Software Development Engineer Intern", "company_name":"INVOLYNK"})
    assert "Company Verification Agent" in selected
    assert "Web Research Agent" in selected
    assert "Recruiter Verification Agent" in selected


def test_risk_assessment_deduplicates_same_payment_issue_and_keeps_source_link():
    results = {
        "Job Analysis Agent": {"agent_name":"Job Analysis Agent", "status":"completed", "summary":"Payment found", "findings":[{"label":"Recruitment payment request", "detail":"Demand", "severity":"high", "evidence":"Pay Rs. 500 application fee", "source_url":"https://example.org/job"}], "evidence":[]},
        "Fraud Detection Agent": {"agent_name":"Fraud Detection Agent", "status":"completed", "summary":"Payment found", "findings":[{"label":"Recruitment payment request", "detail":"Demand repeated", "severity":"high", "evidence":"Candidates must pay application fee", "source_url":"https://example.org/job"}], "evidence":[]},
    }
    assessment = risk_assessment(results, "Company: Example\nApplication Fee: Rs. 500")
    assert len(assessment["score_breakdown"]) == 1
    assert assessment["risk_score"] == 28
    assert assessment["score_breakdown"][0]["source_url"] == "https://example.org/job"
    assert "Pay Rs. 500" in assessment["score_breakdown"][0]["evidence"]


def test_company_verification_skips_only_when_company_name_is_absent(monkeypatch):
    from app.agents import specialists
    async def unexpected_search(*args, **kwargs):
        raise AssertionError("Missing company name should not trigger verification research")
    monkeypatch.setattr(specialists, "search_public_evidence", unexpected_search)
    result = asyncio.run(company_verification({"company_name":"  ", "company_website_url":"https://example.org"}))
    selected = select_agents({"content":"", "url":"https://example.org"})
    assert result.status == "skipped"
    assert "Company Verification Agent" not in selected


def test_company_name_only_is_promoted_into_supervisor_plan():
    selected = select_agents({"company_name":"Oasis Infobyte", "content":""})
    assert "Company Verification Agent" in selected
    assert "Web Research Agent" in selected
