from datetime import datetime, timezone
import re
from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query, Response
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload
from app.agents.runner import create_run, execute_investigation
from app.api.deps import current_user
from app.core.config import settings
from app.database.session import get_db
from app.models import Investigation, SafetyAlert, User, VerificationRecord
from app.agents.extractors import extract_job_fields
from app.services.rate_limit import allow_investigation

router = APIRouter(prefix="/api/investigations", tags=["investigations"])


def _iso(value):
    return value.isoformat() if value else None


def _report(item: Investigation) -> dict:
    source = item.verification
    job_text = source.extracted_content or (source.original_input if source.input_type in {"text", "url", "company", "recruiter", "offer"} else "")
    extracted_fields, _ = extract_job_fields(job_text)
    job_execution = next((agent for agent in item.executions if agent.agent_name == "Job Analysis Agent"), None)
    agent_fields = ((job_execution.result or {}).get("metadata", {}) or {}).get("extracted_fields", {}) if job_execution else {}
    extracted_fields = {**extracted_fields, **agent_fields}
    url_id_match = re.search(r"/(?:jobs?|jobsearch/job)/(\d{4,})(?:/|$|\?)", source.original_input or "", re.I)
    submitted_url_job_id = url_id_match.group(1) if source.input_type == "url" and url_id_match else None
    company_execution = next((agent for agent in item.executions if agent.agent_name == "Company Verification Agent"), None)
    company_metadata = (company_execution.result or {}).get("metadata", {}) if company_execution else {}
    for field_name in ("company_name", "job_title", "job_id"):
        fallback = (company_metadata.get("submitted_job_id") or submitted_url_job_id) if field_name == "job_id" else company_metadata.get(field_name)
        if not extracted_fields.get(field_name) and fallback:
            extracted_fields[field_name] = fallback
    web_execution = next((agent for agent in item.executions if agent.agent_name == "Web Research Agent"), None)
    web_metadata = (web_execution.result or {}).get("metadata", {}) if web_execution else {}
    job_listing_checks = company_metadata.get("job_listing_checks") or web_metadata.get("job_listing_checks", [])
    exact_listing = next((listing for listing in job_listing_checks if listing.get("direct_verification_evidence")), None)
    listing_status = company_metadata.get("job_listing_verification_status", "not_established")
    if exact_listing:
        exact_match_label = "yes"
    elif listing_status == "exact_submitted_listing_not_confirmed":
        exact_match_label = "no"
    else:
        exact_match_label = "not_established"
    job_execution_result = job_execution.result or {} if job_execution else {}
    job_result_evidence = job_execution_result.get("evidence", [])
    experience_evidence = next((evidence for evidence in job_result_evidence
                                if "Extracted experience" in evidence.get("statement", "")), None)
    experience_value = extracted_fields.get("experience")
    extracted_fields["experience"] = experience_value
    extracted_fields["experience_status"] = "stated" if experience_value else "not_specified"
    risk_execution = next((agent for agent in item.executions if agent.agent_name == "Risk Assessment Agent"), None)
    risk_metadata = (risk_execution.result or {}).get("metadata", {}) if risk_execution else {}
    recruiter_execution = next((agent for agent in item.executions if agent.agent_name == "Recruiter Verification Agent"), None)
    recruiter_result = (recruiter_execution.result or {}) if recruiter_execution else {}
    recruiter_metadata = recruiter_result.get("metadata", {})
    return {
        "id": item.id, "status": item.status, "created_at": _iso(item.created_at), "started_at": _iso(item.started_at), "finished_at": _iso(item.finished_at),
        "risk_score": item.risk_score, "risk_category": item.risk_category, "confidence": item.confidence,
        "evidence_coverage": item.evidence_coverage, "summary": item.summary, "recommendations": item.recommendations or [],
        "submission": {"id": source.id, "input_type": source.input_type, "original_input": source.original_input,
                       "extracted_content": source.extracted_content, "processing_status": source.processing_status,
                       "related_verification_id": source.related_verification_id,
                       "verification_status": source.verification_status, "created_at": _iso(source.created_at)},
        "job_information": extracted_fields,
        "company_information": {"name": extracted_fields.get("company_name") or company_metadata.get("company_name"),
                                "submitted_url": source.original_input if source.input_type == "url" else None,
                                "final_url": company_metadata.get("final_url"),
                                "identity_status": company_metadata.get("verification_outcome", "Not independently verified"),
                                "user_provided_website": company_metadata.get("user_provided_website"),
                                "discovered_website": company_metadata.get("discovered_website"),
                                "website_display_status": company_metadata.get("website_display_status", "Website not supplied."),
                                "website_ownership_status": company_metadata.get("website_ownership_status", "not_applicable"),
                                "website_verification_status": company_metadata.get("website_verification_status", "not_supplied"),
                                "submitted_job_id": extracted_fields.get("job_id") or submitted_url_job_id,
                                "discovered_job_ids": list(dict.fromkeys(listing.get("job_id") for listing in job_listing_checks if listing.get("job_id"))),
                                "exact_match": exact_match_label,
                                "job_listing_verification_status": listing_status,
                                "job_listing_explanation": company_metadata.get("job_listing_explanation", "Exact listing match was not established by available evidence."),
                                "job_listing_checks": job_listing_checks},
        "experience_information": {"value": experience_value, "status": "stated" if experience_value else "not_specified",
                                    "evidence": experience_evidence.get("source_excerpt") if experience_evidence else None,
                                    "source_title": experience_evidence.get("source_title") if experience_evidence else None},
        "recruiter_information": {"execution_status": recruiter_execution.status if recruiter_execution else "not_run",
                                   "verification_outcome": recruiter_metadata.get("verification_outcome", "Insufficient Evidence"),
                                   "explanation": recruiter_result.get("summary", "Recruiter verification was not available."),
                                   "name": recruiter_metadata.get("recruiter_name"),
                                   "name_source": recruiter_metadata.get("recruiter_name_source"),
                                   "email_count": len(recruiter_metadata.get("recruiter_emails", [])),
                                   "phone_count": len(recruiter_metadata.get("recruiter_phones", [])),
                                   "contact_sources": recruiter_metadata.get("contact_sources", [])},
        "risk_indicators": risk_metadata.get("score_breakdown", []),
        "verification_limitations": ["Risk categories are screening assessments, not proof of fraud or a guarantee of safety.",
                                     "User submitted details and public pages are not independently authenticated.",
                                     "Mailbox ownership, corporate registry status and authority to hire may remain unverified."],
        "agents": [{"id": agent.id, "agent_name": agent.agent_name, "status": agent.status, "stage": agent.stage,
                    "result": agent.result, "error_message": agent.error_message, "started_at": _iso(agent.started_at),
                    "finished_at": _iso(agent.finished_at), "duration_ms": agent.duration_ms} for agent in item.executions],
        "evidence": [{"id": evidence.id, "agent_name": evidence.agent_name, "evidence_type": evidence.evidence_type,
                      "statement": evidence.statement, "source_title": evidence.source_title, "source_url": evidence.source_url,
                      "source_excerpt": evidence.source_excerpt, "retrieved_at": _iso(evidence.retrieved_at),
                      "is_verified_fact": evidence.is_verified_fact} for evidence in item.evidence],
    }


@router.post("/verification/{verification_id}", status_code=202)
def start_investigation(verification_id: int, background: BackgroundTasks, db: Session = Depends(get_db), user: User = Depends(current_user)):
    record = db.scalar(select(VerificationRecord).where(VerificationRecord.id == verification_id,
        VerificationRecord.user_id == user.id).with_for_update())
    if not record:
        raise HTTPException(status_code=404, detail="Submission not found")
    existing = db.scalar(select(Investigation).where(Investigation.verification_id == record.id,
        Investigation.user_id == user.id, Investigation.status.in_(["queued", "running"])).order_by(Investigation.id.desc()))
    if existing:
        return {"id": existing.id, "status": existing.status}
    if not allow_investigation(user.id, settings.investigation_requests_per_minute):
        raise HTTPException(status_code=429, detail="Investigation limit reached. Wait a minute before starting another run.")
    item = create_run(db, user.id, record)
    background.add_task(execute_investigation, item.id)
    return {"id": item.id, "status": item.status}


@router.get("")
def list_investigations(limit: int = Query(50, ge=1, le=100), offset: int = Query(0, ge=0), db: Session = Depends(get_db), user: User = Depends(current_user)):
    rows = db.scalars(select(Investigation).options(selectinload(Investigation.verification), selectinload(Investigation.executions)).where(Investigation.user_id == user.id).order_by(Investigation.created_at.desc()).offset(offset).limit(limit)).all()
    result = []
    for row in rows:
        record = row.verification
        source_text = record.extracted_content or (record.original_input if record.input_type in {"text", "url", "company", "recruiter", "offer"} else "")
        fields, _ = extract_job_fields(source_text)
        job = next((agent for agent in row.executions if agent.agent_name == "Job Analysis Agent"), None)
        fields.update(((job.result or {}).get("metadata", {}) or {}).get("extracted_fields", {}) if job else {})
        url_id_match = re.search(r"/(?:jobs?|jobsearch/job)/(\d{4,})(?:/|$|\?)", record.original_input or "", re.I)
        submitted_url_job_id = url_id_match.group(1) if record.input_type == "url" and url_id_match else None
        company = next((agent for agent in row.executions if agent.agent_name == "Company Verification Agent"), None)
        metadata = ((company.result or {}).get("metadata", {}) or {}) if company else {}
        for field_name in ("company_name", "job_title", "job_id"):
            metadata_field = "submitted_job_id" if field_name == "job_id" else field_name
            fallback = (metadata.get("submitted_job_id") or submitted_url_job_id) if field_name == "job_id" else metadata.get(metadata_field)
            if not fields.get(field_name) and fallback:
                fields[field_name] = fallback
        listing_checks = metadata.get("job_listing_checks", [])
        discovered_ids = list(dict.fromkeys(check.get("job_id") for check in listing_checks if check.get("job_id")))
        exact_match = ("yes" if any(check.get("direct_verification_evidence") for check in listing_checks) else
                       "no" if any(check.get("exact_match_status") == "mismatch" for check in listing_checks) else "not_established")
        result.append({"id": row.id, "verification_id": row.verification_id, "submission": record.original_input[:240],
             "input_type": record.input_type, "status": row.status, "risk_score": row.risk_score,
             "risk_category": row.risk_category, "created_at": _iso(row.created_at), "finished_at": _iso(row.finished_at),
             "company_name": fields.get("company_name"), "job_title": fields.get("job_title"), "job_id": fields.get("job_id"),
             "discovered_job_ids": discovered_ids, "exact_match": exact_match,
             "job_listing_verification_status": metadata.get("job_listing_verification_status", "not_established")})
    return result


@router.get("/alerts/current")
def investigation_alerts(db: Session = Depends(get_db), user: User = Depends(current_user)):
    rows = db.scalars(select(SafetyAlert).options(
        selectinload(SafetyAlert.investigation).selectinload(Investigation.verification),
        selectinload(SafetyAlert.investigation).selectinload(Investigation.executions),
    ).where(SafetyAlert.user_id == user.id).order_by(SafetyAlert.created_at.desc()).limit(100)).all()
    result = []
    for alert in rows:
        investigation = alert.investigation
        verification = investigation.verification
        source_text = verification.extracted_content or (verification.original_input if verification.input_type in {"text", "url", "company", "recruiter", "offer"} else "")
        fields, _ = extract_job_fields(source_text)
        risk_agent = next((agent for agent in investigation.executions if agent.agent_name == "Risk Assessment Agent"), None)
        breakdown = ((risk_agent.result or {}).get("metadata", {}) or {}).get("score_breakdown", []) if risk_agent else []
        result.append({"id": alert.id, "investigation_id": alert.investigation_id, "verification_id": investigation.verification_id,
             "company_or_job": fields.get("company_name") or fields.get("job_title") or verification.original_input[:200],
             "company_name": fields.get("company_name"), "job_title": fields.get("job_title"),
             "risk_score": investigation.risk_score, "risk_category": alert.severity,
             "main_reasons": [{"label": item.get("label"), "detail": item.get("detail"), "evidence": item.get("evidence")}
                              for item in breakdown if (item.get("points") or 0) > 0][:3],
             "title": alert.title, "explanation": alert.explanation,
             "read": alert.read_at is not None, "resolved": alert.resolved_at is not None, "created_at": _iso(alert.created_at)})
    return result


def _owned_alert(alert_id: int, db: Session, user: User) -> SafetyAlert:
    alert = db.scalar(select(SafetyAlert).where(SafetyAlert.id == alert_id, SafetyAlert.user_id == user.id))
    if not alert: raise HTTPException(status_code=404, detail="Safety alert not found")
    return alert


@router.post("/alerts/{alert_id}/read")
def mark_alert_read(alert_id: int, db: Session = Depends(get_db), user: User = Depends(current_user)):
    alert = _owned_alert(alert_id, db, user)
    if alert.read_at is None: alert.read_at = datetime.now(timezone.utc)
    db.commit()
    return {"id": alert.id, "read": True}


@router.post("/alerts/{alert_id}/resolve")
def resolve_alert(alert_id: int, db: Session = Depends(get_db), user: User = Depends(current_user)):
    alert = _owned_alert(alert_id, db, user)
    if alert.resolved_at is None: alert.resolved_at = datetime.now(timezone.utc)
    db.commit()
    return {"id": alert.id, "resolved": True}


@router.get("/{investigation_id}")
def get_investigation(investigation_id: int, db: Session = Depends(get_db), user: User = Depends(current_user)):
    item = db.scalar(select(Investigation).options(selectinload(Investigation.verification), selectinload(Investigation.executions),
                                                   selectinload(Investigation.evidence)).where(Investigation.id == investigation_id, Investigation.user_id == user.id))
    if not item:
        raise HTTPException(status_code=404, detail="Investigation not found")
    item.executions.sort(key=lambda agent: agent.id)
    item.evidence.sort(key=lambda evidence: evidence.id)
    return _report(item)


@router.get("/{investigation_id}/download")
def download_report(investigation_id: int, db: Session = Depends(get_db), user: User = Depends(current_user)):
    item = db.scalar(select(Investigation).options(selectinload(Investigation.verification), selectinload(Investigation.executions),
                                                   selectinload(Investigation.evidence)).where(Investigation.id == investigation_id, Investigation.user_id == user.id))
    if not item:
        raise HTTPException(status_code=404, detail="Investigation not found")
    from json import dumps
    safe_name = f"jobshield-investigation-{item.id}.json"
    return Response(content=dumps(_report(item), ensure_ascii=False, indent=2), media_type="application/json",
                    headers={"Content-Disposition": f'attachment; filename="{safe_name}"'})


@router.get("/{investigation_id}/download/pdf")
def download_report_pdf(investigation_id: int, db: Session = Depends(get_db), user: User = Depends(current_user)):
    item = db.scalar(select(Investigation).options(selectinload(Investigation.verification), selectinload(Investigation.executions),
                                                   selectinload(Investigation.evidence)).where(Investigation.id == investigation_id, Investigation.user_id == user.id))
    if not item:
        raise HTTPException(status_code=404, detail="Investigation not found")
    from io import BytesIO
    from xml.sax.saxutils import escape
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
    from reportlab.lib.units import mm
    from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, Preformatted, KeepTogether
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont
    from pathlib import Path
    font_paths = [Path("C:/Windows/Fonts/arial.ttf"), Path("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf")]
    font_path = next((path for path in font_paths if path.exists()), None)
    if font_path:
        try:
            pdfmetrics.registerFont(TTFont("JobShieldUnicode", str(font_path)))
            body_font = "JobShieldUnicode"
        except Exception:
            body_font = "Helvetica"
    else:
        body_font = "Helvetica"
    report = _report(item)
    stream = BytesIO()
    doc = SimpleDocTemplate(stream, pagesize=A4, rightMargin=18*mm, leftMargin=18*mm, topMargin=16*mm, bottomMargin=16*mm,
                            title=f"JobShield AI Investigation {item.id}", author="JobShield AI")
    styles = getSampleStyleSheet()
    styles.add(ParagraphStyle(name="ReportTitle", parent=styles["Title"], fontName=body_font, textColor=colors.HexColor("#762e46"), fontSize=19, leading=23, spaceAfter=7))
    styles.add(ParagraphStyle(name="ReportHeading", parent=styles["Heading2"], fontName=body_font, textColor=colors.HexColor("#245643"), fontSize=12, leading=15, spaceBefore=14, spaceAfter=6))
    styles.add(ParagraphStyle(name="ReportBody", parent=styles["BodyText"], fontName=body_font, fontSize=9, leading=13, spaceAfter=5))
    styles.add(ParagraphStyle(name="ReportCode", parent=styles["Code"], fontName=body_font, fontSize=8, leading=10, wordWrap="CJK"))
    story = [Paragraph(f"JobShield AI · Investigation #{item.id}", styles["ReportTitle"]),
             Paragraph(f"Status: {escape(report['status'])} · Risk: {escape(report['risk_category'].replace('_', ' '))} · Score: {report['risk_score'] if report['risk_score'] is not None else 'Not assigned'}", styles["ReportBody"]),
             Paragraph(escape(report["summary"] or "Assessment pending."), styles["ReportBody"]),
             Paragraph("Submission", styles["ReportHeading"]),
             Paragraph(f"Type: {escape(report['submission']['input_type'])} · Verification status: {escape(report['submission']['verification_status'])}", styles["ReportBody"]),
             Preformatted(report["submission"]["original_input"], styles["ReportCode"]),
             Paragraph("Extracted job information", styles["ReportHeading"])]
    if report["submission"].get("extracted_content") and report["submission"]["extracted_content"] != report["submission"]["original_input"]:
        story.extend([Paragraph("Extracted document or page text", styles["ReportHeading"]),
                      Preformatted(report["submission"]["extracted_content"][:30_000], styles["ReportCode"])])
    if report["job_information"]:
        rows = [[Paragraph(f"<b>{escape(str(key.replace('_', ' ').title()))}</b>", styles["ReportBody"]), Paragraph(escape(str(value)), styles["ReportBody"])] for key, value in report["job_information"].items()]
        table = Table(rows, colWidths=[42*mm, 124*mm], repeatRows=0)
        table.setStyle(TableStyle([("BACKGROUND", (0, 0), (0, -1), colors.HexColor("#f1eee8")), ("GRID", (0, 0), (-1, -1), .4, colors.HexColor("#d6d2cb")), ("VALIGN", (0, 0), (-1, -1), "TOP"), ("LEFTPADDING", (0, 0), (-1, -1), 7), ("RIGHTPADDING", (0, 0), (-1, -1), 7)]))
        story.append(table)
    else:
        story.append(Paragraph("No structured job fields were extracted from available text.", styles["ReportBody"]))
    story.extend([Paragraph("Company information", styles["ReportHeading"]),
                  Paragraph(f"Company: {escape(str(report['company_information'].get('name') or 'Not extracted'))}", styles["ReportBody"]),
                  Paragraph(f"Identity status: {escape(report['company_information']['identity_status'].replace('_', ' '))}", styles["ReportBody"]),
                  Paragraph(f"Website status: {escape(str(report['company_information'].get('website_display_status') or 'Website not supplied.'))}", styles["ReportBody"]),
                  Paragraph(f"Website access: {escape(str(report['company_information'].get('website_verification_status') or 'not checked').replace('_', ' '))}", styles["ReportBody"])])
    if report["company_information"].get("final_url"):
        story.append(Paragraph(f"Final public page URL: {escape(report['company_information']['final_url'])}", styles["ReportBody"]))
    story.extend([Paragraph("Job listing verification", styles["ReportHeading"]),
                  Paragraph(f"Submitted Job ID: {escape(str(report['company_information'].get('submitted_job_id') or 'Not stated'))}", styles["ReportBody"]),
                  Paragraph(f"Discovered Job IDs: {escape(', '.join(report['company_information'].get('discovered_job_ids', [])) or 'None found')}", styles["ReportBody"]),
                  Paragraph(f"Exact match: {escape(report['company_information'].get('exact_match', 'not_established'))}", styles["ReportBody"]),
                  Paragraph(f"Listing status: {escape(str(report['company_information'].get('job_listing_verification_status', 'not_established')).replace('_', ' '))}", styles["ReportBody"]),
                  Paragraph(escape(str(report['company_information'].get('job_listing_explanation') or 'Exact listing match was not established.')), styles["ReportBody"]),
                  Paragraph(f"Experience requirement: {escape(str(report['experience_information'].get('value') or 'Not specified'))}", styles["ReportBody"]),
                  Paragraph(f"Experience evidence: {escape(str(report['experience_information'].get('evidence') or 'No explicit experience requirement found in submitted text.'))}", styles["ReportBody"]),
                  Paragraph("Recruiter verification", styles["ReportHeading"]),
                  Paragraph(f"Status: {escape(str(report['recruiter_information'].get('execution_status', 'not_run')))} · {escape(str(report['recruiter_information'].get('verification_outcome', 'Insufficient Evidence')))}", styles["ReportBody"]),
                  Paragraph(escape(str(report['recruiter_information'].get('explanation') or 'Recruiter contact details were not provided or independently found.')), styles["ReportBody"])])
    for listing in report["company_information"].get("job_listing_checks", []):
        listing_lines = [f"Listing: {listing.get('job_title') or listing.get('source_title') or 'Public job listing'}",
                         f"Company: {listing.get('company') or 'Not stated'} · Job ID: {listing.get('job_id') or 'Not stated'} · Location: {listing.get('location') or 'Not stated'}",
                         f"Exact match: {listing.get('exact_match_status', 'not_established')} · Source category: {listing.get('source_category', 'unclassified')}",
                         str(listing.get('explanation') or '')]
        story.extend(Paragraph(escape(line), styles["ReportBody"]) for line in listing_lines if line)
        if listing.get("source_url"):
            story.append(Paragraph(f"Source: {escape(listing['source_url'])}", styles["ReportBody"]))
        if listing.get("retrieved_at"):
            story.append(Paragraph(f"Retrieved at: {escape(listing['retrieved_at'])}", styles["ReportBody"]))
    story.extend([Paragraph("Risk indicators", styles["ReportHeading"])])
    story.extend(Paragraph(f"• {escape(str(indicator.get('label', 'Indicator')))} ({escape(str(indicator.get('severity', 'info')))}, {indicator.get('points', 0)} points): {escape(str(indicator.get('evidence') or 'No quoted evidence'))}{(' Source: ' + escape(str(indicator.get('source_url')))) if indicator.get('source_url') else ''}", styles["ReportBody"]) for indicator in report["risk_indicators"])
    if not report["risk_indicators"]: story.append(Paragraph("No risk indicators were returned by the completed checks.", styles["ReportBody"]))
    story.append(Paragraph("Agent execution history", styles["ReportHeading"]))
    for agent in report["agents"]:
        story.append(Paragraph(f"<b>{escape(agent['agent_name'])}</b> · {escape(agent['status'])} · {escape(agent['stage'])} · {agent['duration_ms'] if agent['duration_ms'] is not None else '—'} ms", styles["ReportBody"]))
        if agent.get("result", {}).get("summary"):
            story.append(Paragraph(escape(agent["result"]["summary"]), styles["ReportBody"]))
    story.append(Paragraph("Findings and evidence", styles["ReportHeading"]))
    for evidence in report["evidence"]:
        title = escape(evidence.get("source_title") or evidence["evidence_type"])
        body = escape(evidence["statement"])
        parts = [Paragraph(f"<b>{title}</b> · {'Independently verified' if evidence['is_verified_fact'] else 'Unverified source or claim'}", styles["ReportBody"]), Paragraph(body, styles["ReportBody"])]
        if evidence.get("source_url"): parts.append(Paragraph(f"Source: {escape(evidence['source_url'])}", styles["ReportBody"]))
        if evidence.get("source_excerpt"): parts.append(Preformatted(evidence["source_excerpt"], styles["ReportCode"]))
        story.append(KeepTogether(parts))
    story.append(Paragraph("Safety recommendations", styles["ReportHeading"]))
    story.extend(Paragraph(f"• {escape(str(value))}", styles["ReportBody"]) for value in report["recommendations"])
    story.append(Paragraph("Verification limitations", styles["ReportHeading"]))
    story.extend(Paragraph(f"• {escape(value)}", styles["ReportBody"]) for value in report["verification_limitations"])
    doc.build(story)
    return Response(content=stream.getvalue(), media_type="application/pdf",
                    headers={"Content-Disposition": f'attachment; filename="jobshield-investigation-{item.id}.pdf"'})
