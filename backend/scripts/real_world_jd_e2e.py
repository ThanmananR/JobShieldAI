"""Run real official career URLs through the unmocked API and agent pipeline.

Set TEST_DATABASE_URL to a dedicated disposable PostgreSQL test database before
running. This script refuses the configured application database and never
prints provider keys or database credentials.
"""
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4
import json
import os

from dotenv import dotenv_values
from sqlalchemy import create_engine
from sqlalchemy.engine import make_url
from sqlalchemy.orm import sessionmaker
from fastapi.testclient import TestClient


ROOT = Path(__file__).resolve().parents[1]
APP_URL = dotenv_values(ROOT / ".env").get("DATABASE_URL")
TEST_URL = os.environ.get("TEST_DATABASE_URL")
if not TEST_URL:
    raise SystemExit("TEST_DATABASE_URL is required; refusing to run real JD investigations")
if not APP_URL:
    raise SystemExit("Cannot verify isolation because the configured application database URL is unavailable")


def identity(value: str) -> tuple[str | None, int | None, str | None]:
    parsed = make_url(value)
    return parsed.host, parsed.port, parsed.database


if identity(TEST_URL) == identity(APP_URL):
    raise SystemExit("TEST_DATABASE_URL matches the application database; refusing to run")

# Set the worker engine URL before importing the application database module.
os.environ["DATABASE_URL"] = TEST_URL
os.environ["TEST_DATABASE_URL"] = TEST_URL

from app.api.deps import current_user
from app.core.config import settings
from app.database.session import Base, get_db
from app.main import app as fastapi_app
from app.services.provider_health import provider_statuses
import app.models  # register all metadata before test-only schema creation

if not settings.gemini_api_key or not settings.tavily_api_key:
    raise SystemExit("Gemini and Tavily credentials must be configured for this real-provider run")
if settings.llm_provider.lower() != "gemini":
    raise SystemExit("Set LLM_PROVIDER=gemini for this run; no provider is changed automatically")

engine = create_engine(TEST_URL, pool_pre_ping=True)
if identity(str(engine.url)) == identity(APP_URL):
    raise SystemExit("Resolved test engine matches the application database; refusing to run")
Base.metadata.create_all(engine)
SessionForE2E = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


def override_db():
    session = SessionForE2E()
    try:
        yield session
    finally:
        session.close()


fastapi_app.dependency_overrides[get_db] = override_db
jobs = [
    {
        "company": "Amazon",
        "expected_title": "SDE I Intern, Amazon University Talent Acquisition",
        "job_id": "10572995",
        "category": "six-month India software engineering internship",
        "url": "https://www.amazon.jobs/en/jobs/10572995/sde-i-intern-amazon-university-talent-acquisition",
    },
    {
        "company": "Amazon",
        "expected_title": "Data Scientist-1 Intern-Jan 2027 (6 months)",
        "job_id": "10512030",
        "category": "six-month India data science internship",
        "url": "https://www.amazon.jobs/en/jobs/10512030/data-scientist-1-intern-jan-2027-6-months-amazon-university-talent-acquisition",
    },
    {
        "company": "Oracle",
        "expected_title": "Software Developer Engineer",
        "job_id": "352946",
        "category": "Bengaluru regular software engineering, 0 to 2+ years",
        "url": "https://careers.oracle.com/en/sites/jobsearch/job/352946",
    },
    {
        "company": "Oracle",
        "expected_title": "Application Solution Developer 2",
        "job_id": "353801",
        "category": "Bengaluru regular application developer, 3 to 5+ years",
        "url": "https://careers.oracle.com/en/sites/jobsearch/job/353801",
    },
]
requested_job_ids = {value.strip() for value in os.getenv("REAL_JD_JOB_IDS", "").split(",") if value.strip()}
if requested_job_ids:
    jobs = [job for job in jobs if job["job_id"] in requested_job_ids]
    if {job["job_id"] for job in jobs} != requested_job_ids:
        raise SystemExit("REAL_JD_JOB_IDS contains an unsupported listing ID")

results = []
email = f"real-jd-e2e-{uuid4().hex}@example.com"
with TestClient(fastapi_app) as client:
    registered = client.post("/api/auth/register", json={
        "full_name": "JobShield Real JD E2E Test", "email": email,
        "password": f"E2e-{uuid4().hex}-test-password",
    })
    if registered.status_code != 201:
        raise RuntimeError(f"Synthetic test account registration failed: HTTP {registered.status_code}")
    headers = {"Authorization": f"Bearer {registered.json()['access_token']}"}

    for job in jobs:
        submitted = client.post("/api/scanner/url", headers=headers, json={"url": job["url"]})
        if submitted.status_code != 201:
            results.append({**job, "submission_http": submitted.status_code, "error": submitted.text[:300]})
            continue
        started = client.post(f"/api/investigations/verification/{submitted.json()['id']}", headers=headers)
        if started.status_code != 202:
            results.append({**job, "verification_id": submitted.json()["id"],
                            "start_http": started.status_code, "error": started.text[:300]})
            continue
        investigation_id = started.json()["id"]
        report_response = client.get(f"/api/investigations/{investigation_id}", headers=headers)
        if report_response.status_code != 200:
            results.append({**job, "investigation_id": investigation_id,
                            "report_http": report_response.status_code})
            continue
        report = report_response.json()
        exported = client.get(f"/api/investigations/{investigation_id}/download", headers=headers)
        pdf = client.get(f"/api/investigations/{investigation_id}/download/pdf", headers=headers)
        pdf_text = ""
        if pdf.status_code == 200 and pdf.content.startswith(b"%PDF-"):
            import pymupdf
            document = pymupdf.open(stream=pdf.content, filetype="pdf")
            pdf_text = "\n".join(page.get_text() for page in document)
            document.close()
        history = client.get("/api/investigations", headers=headers).json()
        history_row = next((row for row in history if row["id"] == investigation_id), None)
        results.append({
            **job,
            "run_completed_at": datetime.now(timezone.utc).isoformat(),
            "verification_id": submitted.json()["id"],
            "investigation_id": investigation_id,
            "investigation_status": report.get("status"),
            "risk_score": report.get("risk_score"),
            "risk_category": report.get("risk_category"),
            "actual_company": report.get("job_information", {}).get("company_name"),
            "actual_job_title": report.get("job_information", {}).get("job_title"),
            "actual_job_id": report.get("job_information", {}).get("job_id"),
            "processing_status": report.get("submission", {}).get("processing_status"),
            "extracted_text_chars": len(report.get("submission", {}).get("extracted_content") or ""),
            "payment_status": report.get("job_information", {}).get("payment_status"),
            "compensation_status": report.get("job_information", {}).get("compensation_status"),
            "experience": report.get("job_information", {}).get("experience"),
            "exact_match": report.get("company_information", {}).get("exact_match"),
            "job_listing_status": report.get("company_information", {}).get("job_listing_verification_status"),
            "agents": [{"name": agent.get("agent_name"), "status": agent.get("status"),
                        "duration_ms": agent.get("duration_ms"),
                        "error": agent.get("error_message"),
                        "summary": (agent.get("result") or {}).get("summary", "")[:180],
                        "metadata": {key: value for key, value in ((agent.get("result") or {}).get("metadata") or {}).items()
                                     if key in {"provider_status", "llm_status", "verification_status", "verification_outcome",
                                                "job_listing_verification_status", "submitted_job_id", "recruiter_emails",
                                                "recruiter_phones", "recruiter_name", "contact_sources", "risk_score",
                                                "risk_category", "relevant_source_count", "excluded_unrelated_result_count"}}}
                       for agent in report.get("agents", [])],
            "evidence_count": len(report.get("evidence", [])),
            "finding_count": len(report.get("risk_indicators", [])),
            "dashboard_history_consistent": bool(history_row and history_row.get("risk_score") == report.get("risk_score")
                                                   and history_row.get("risk_category") == report.get("risk_category")),
            "json_export_consistent": bool(exported.status_code == 200 and exported.json().get("risk_score") == report.get("risk_score")),
            "pdf_valid": bool(pdf.status_code == 200 and pdf.content.startswith(b"%PDF-")
                               and (report.get("risk_score") is None or f"Score: {report['risk_score']}" in pdf_text)),
        })

compact_results = []
for result in results:
    compact = {key: value for key, value in result.items() if key not in {"agents"}}
    compact["agents"] = [{"name": agent["name"], "status": agent["status"],
                          "duration_ms": agent["duration_ms"], "error": agent["error"],
                          "summary": agent["summary"]}
                         for agent in result.get("agents", [])]
    compact["agent_key_metadata"] = {agent["name"]: agent["metadata"] for agent in result.get("agents", [])
                                     if agent["name"] in {"Job Analysis Agent", "Web Research Agent",
                                                          "Company Verification Agent", "Recruiter Verification Agent",
                                                          "Risk Assessment Agent"}}
    compact_results.append(compact)
print(json.dumps({"test_database": make_url(TEST_URL).database,
                  "provider_mode": settings.llm_provider,
                  "provider_keys_present": {"gemini": bool(settings.gemini_api_key), "tavily": bool(settings.tavily_api_key)},
                  "provider_statuses": provider_statuses(),
                  "results": compact_results}, ensure_ascii=False, indent=2, default=str))
fastapi_app.dependency_overrides.clear()
engine.dispose()
