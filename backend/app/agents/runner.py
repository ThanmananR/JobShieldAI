import asyncio
import logging
import os
import re
from datetime import datetime, timezone
from sqlalchemy import select
from sqlalchemy.engine import make_url
from app.agents.graph import AGENTS, build_investigation_graph, select_agents, set_execution
from app.agents.extractors import extract_job_fields, find_urls
from app.core.config import settings
from app.database.session import SessionLocal
from app.models import AgentExecution, AgentFinding, Investigation, InvestigationEvidence, SafetyAlert, VerificationRecord
from app.services.safe_fetch import fetch_public_page

logger = logging.getLogger(__name__)


def create_run(db, user_id: int, verification: VerificationRecord) -> Investigation:
    investigation = Investigation(user_id=user_id, verification_id=verification.id, status="queued", risk_category="insufficient_evidence")
    db.add(investigation)
    db.flush()
    for name in AGENTS:
        db.add(AgentExecution(investigation_id=investigation.id, agent_name=name, status="queued", stage="Queued"))
    db.commit()
    db.refresh(investigation)
    return investigation


def _finish_failed(investigation_id: int, reason: str) -> None:
    now = datetime.now(timezone.utc)
    with SessionLocal() as db:
        investigation = db.get(Investigation, investigation_id)
        if investigation:
            investigation.status = "failed"
            investigation.summary = "The investigation workflow could not complete. No risk result was produced."
            investigation.finished_at = now
            for execution in db.scalars(select(AgentExecution).where(AgentExecution.investigation_id == investigation_id, AgentExecution.status.in_(["queued", "running"]))):
                execution.status = "failed"
                execution.stage = "Workflow failed"
                execution.error_message = reason[:500]
                execution.finished_at = now
            db.commit()


async def execute_investigation(investigation_id: int) -> None:
    # FastAPI background tasks use SessionLocal rather than the request's DB
    # dependency. Refuse to let tests invoke that worker unless app settings
    # were initialized from the dedicated test URL before imports.
    if os.getenv("PYTEST_CURRENT_TEST"):
        test_database_url = os.getenv("TEST_DATABASE_URL")
        configured = make_url(settings.database_url) if test_database_url else None
        isolated = make_url(test_database_url) if test_database_url else None
        same_database = bool(configured and isolated and (configured.host, configured.port, configured.database) ==
                             (isolated.host, isolated.port, isolated.database))
        if not same_database:
            raise RuntimeError("Investigation worker blocked: test database isolation is not verified")
    with SessionLocal() as db:
        investigation = db.scalar(select(Investigation).where(Investigation.id == investigation_id).with_for_update())
        if not investigation or investigation.status != "queued":
            # A worker may be delivered more than once by a task queue or a
            # concurrent duplicate request. Claim queued runs atomically so a
            # finished/running investigation cannot append duplicate evidence.
            return
        investigation.status = "running"
        investigation.started_at = datetime.now(timezone.utc)
        db.commit()
        record = db.scalar(select(VerificationRecord).where(VerificationRecord.id == investigation.verification_id,
                                                             VerificationRecord.user_id == investigation.user_id))
        if not record:
            _finish_failed(investigation_id, "Submission no longer exists")
            return
        related = db.get(VerificationRecord, record.related_verification_id) if record.related_verification_id else None
        if related and related.user_id != investigation.user_id:
            related = None
        text_input_types = {"text", "url", "company", "recruiter"}
        content = record.extracted_content or (record.original_input if record.input_type in text_input_types else "")
        extracted_fields, _ = extract_job_fields(content)
        submitted_url = record.original_input if record.input_type == "url" else next(iter(find_urls(content)), "")
        # Career sites commonly place the employer's listing ID directly in
        # the URL even when their client-rendered page cannot be text-fetched.
        # Retain it as submitted metadata; it is not independent verification.
        url_job_match = re.search(r"/(?:jobs?|jobsearch/job)/(\d{4,})(?:/|$|\?)", submitted_url, re.I)
        context = {"investigation_id": investigation_id, "verification_id": record.id, "user_id": record.user_id,
                   "input_type": record.input_type,
                   "original_input": record.original_input, "extracted_content": record.extracted_content,
                   "content": content, "related_job_content": (related.extracted_content or (related.original_input if related.input_type in text_input_types else "")) if related else "",
                   "url": submitted_url,
                   "company_name": extracted_fields.get("company_name"),
                   "job_title": extracted_fields.get("job_title"),
                   "job_id": extracted_fields.get("job_id") or (url_job_match.group(1) if url_job_match else None),
                   "location": extracted_fields.get("location"),
                   "company_website_url": extracted_fields.get("official_website"),
                   "llm_enabled": settings.llm_provider.lower() != "none"}
        context["selected_agents"] = select_agents(context)
    if context.get("url"):
        try:
            fetched = await asyncio.wait_for(asyncio.to_thread(fetch_public_page, context["url"]), timeout=12)
        except asyncio.TimeoutError:
            fetched = {"status": "unavailable", "error": "Public host resolution exceeded the 12 second limit", "final_url": context["url"], "text": ""}
        except Exception as error:
            fetched = {"status": "unavailable", "error": f"Public page check failed ({type(error).__name__})", "final_url": context["url"], "text": ""}
        context["url_page"] = fetched
        if fetched.get("status") == "completed":
            context["content"] = "\n".join(part for part in (context.get("content", ""), fetched.get("text", "")) if part)
            if record.input_type == "url" and fetched.get("text"):
                with SessionLocal() as db:
                    source_record = db.scalar(select(VerificationRecord).where(
                        VerificationRecord.id == context["verification_id"],
                        VerificationRecord.user_id == context["user_id"]))
                    if source_record and not source_record.extracted_content:
                        source_record.extracted_content = fetched["text"][:100_000]
                        source_record.processing_status = "text_extracted"
                        db.commit()
        else:
            context["url_fetch_error"] = fetched.get("error", "The public page could not be retrieved safely")
    company_url = context.get("company_website_url")
    if company_url:
        same_url = company_url.rstrip("/").lower() == str(context.get("url", "")).rstrip("/").lower()
        if same_url:
            company_page = context.get("url_page", {})
        else:
            try:
                company_page = await asyncio.wait_for(asyncio.to_thread(fetch_public_page, company_url), timeout=12)
            except asyncio.TimeoutError:
                company_page = {"status": "unavailable", "error": "Company page fetch timed out", "final_url": company_url, "text": ""}
            except Exception as error:
                company_page = {"status": "unavailable", "error": type(error).__name__, "final_url": company_url, "text": ""}
        context["company_url_page"] = company_page
        context["company_website_final_url"] = company_page.get("final_url") or company_url
        context["company_website_text"] = company_page.get("text", "") if company_page.get("status") == "completed" else ""
    # URL submissions do not contain the listing text until after the safe
    # fetch. Rebuild the shared extraction context and supervisor plan only
    # after that content is available, or URL investigations skip job/fraud
    # analysis despite having a readable description.
    fetched_fields, _ = extract_job_fields("\n".join(part for part in (
        context.get("content", ""), context.get("company_website_text", "")) if part))
    for field_name in ("company_name", "job_title", "job_id", "location", "company_website_url"):
        if not context.get(field_name) and fetched_fields.get(field_name):
            context[field_name] = fetched_fields[field_name]
    context["selected_agents"] = select_agents(context)
    try:
        graph = build_investigation_graph(context["selected_agents"])
        state = await asyncio.wait_for(graph.ainvoke({"context": context, "results": {}}), timeout=settings.investigation_timeout_seconds)
        assessment = state.get("assessment", {})
        now = datetime.now(timezone.utc)
        with SessionLocal() as db:
            investigation = db.get(Investigation, investigation_id)
            if not investigation:
                return
            results = state.get("results", {})
            failed = any(item.get("status") == "failed" for item in results.values())
            incomplete = any(item.get("status") in {"partial", "unavailable"} for item in results.values())
            investigation.status = "partial" if failed or incomplete else "completed"
            investigation.risk_score = assessment.get("risk_score")
            investigation.risk_category = assessment.get("risk_category", "insufficient_evidence")
            investigation.confidence = assessment.get("confidence")
            investigation.evidence_coverage = assessment.get("evidence_coverage", 0)
            investigation.summary = assessment.get("summary", "No assessment was returned.")
            investigation.recommendations = assessment.get("recommendations", [])
            investigation.finished_at = now
            if investigation.risk_category in {"high_risk", "critical_risk"}:
                existing_alert = db.scalar(select(SafetyAlert).where(SafetyAlert.investigation_id == investigation_id))
                if not existing_alert:
                    db.add(SafetyAlert(user_id=investigation.user_id, investigation_id=investigation_id,
                        severity=investigation.risk_category, title="High risk recruitment investigation",
                        explanation=investigation.summary or "This investigation returned a high or critical risk assessment. Review the cited evidence before taking action."))
            for agent_name, raw in results.items():
                for item in raw.get("findings", []):
                    db.add(AgentFinding(verification_id=investigation.verification_id, investigation_id=investigation_id,
                        agent_name=agent_name, execution_status=raw.get("status", "completed"), findings=item.get("detail", item.get("label", "")),
                        evidence=item.get("evidence"), confidence=assessment.get("confidence"), risk_level=item.get("severity")))
                    if item.get("evidence"):
                        db.add(InvestigationEvidence(investigation_id=investigation_id, agent_name=agent_name,
                            evidence_type="submitted_content", statement=f"Quoted text supporting the {item.get('label', 'screening indicator')} indicator. This is user-supplied content, not an independently verified fact.",
                            source_title="User submission", source_excerpt=item["evidence"], is_verified_fact=False))
                for evidence in raw.get("evidence", []):
                    db.add(InvestigationEvidence(investigation_id=investigation_id, agent_name=agent_name,
                        evidence_type=evidence.get("evidence_type", "submitted_content"), statement=evidence.get("statement", ""),
                        source_title=evidence.get("source_title"), source_url=evidence.get("source_url"),
                        source_excerpt=evidence.get("source_excerpt"), is_verified_fact=bool(evidence.get("is_verified_fact", False))))
            assessment_result = state.get("assessment", {})
            risk_result = {"agent_name": "Risk Assessment Agent", "status": "completed", "summary": investigation.summary,
                           "findings": assessment_result.get("unique_findings", []),
                           "metadata": {"risk_score": investigation.risk_score, "risk_category": investigation.risk_category,
                                        "confidence": investigation.confidence, "evidence_coverage": investigation.evidence_coverage,
                                        "score_breakdown": assessment_result.get("score_breakdown", [])}}
            risk_run = db.scalar(select(AgentExecution).where(AgentExecution.investigation_id == investigation_id,
                                                              AgentExecution.agent_name == "Risk Assessment Agent"))
            if risk_run:
                risk_run.result = risk_result
            consolidated = [finding for raw in results.values() for finding in raw.get("findings", [])]
            supervisor_result = {"agent_name": "Supervisor Agent", "status": "completed", "summary": investigation.summary,
                                 "findings": consolidated, "metadata": {"specialists": list(results), "workflow": "LangGraph",
                                     "findings_consolidated": len(consolidated)}}
            supervisor = db.scalar(select(AgentExecution).where(AgentExecution.investigation_id == investigation_id,
                                                                AgentExecution.agent_name == "Supervisor Agent"))
            if supervisor:
                supervisor.status = "completed"
                supervisor.stage = "Report consolidated"
                supervisor.result = supervisor_result
                supervisor.finished_at = now
                if supervisor.started_at:
                    supervisor.duration_ms = max(0, int((now - supervisor.started_at).total_seconds() * 1000))
            db.commit()
    except Exception as error:
        # Keep the user-facing failure message free of provider payloads and
        # connection strings, while preserving a traceback for local diagnosis.
        logger.exception("Investigation %s workflow or result persistence failed (%s)", investigation_id, type(error).__name__)
        _finish_failed(investigation_id, type(error).__name__)
