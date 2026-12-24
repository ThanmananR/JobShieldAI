"""Read-only compact inspection of isolated real-JD E2E test records."""
from dotenv import dotenv_values
from sqlalchemy import select
from sqlalchemy.engine import make_url
import os
import sys

root = os.path.dirname(os.path.dirname(__file__))
sys.path.insert(0, root)
app_url = dotenv_values(os.path.join(root, ".env"))["DATABASE_URL"]
test_url = make_url(app_url).set(database="jobshield_test_codex_bd543940b8").render_as_string(hide_password=False)
os.environ["DATABASE_URL"] = test_url
os.environ["TEST_DATABASE_URL"] = test_url

from app.database.session import SessionLocal
from app.models import AgentExecution, VerificationRecord

with SessionLocal() as db:
    for investigation_id in range(1, 5):
        execution = db.scalar(select(AgentExecution).where(
            AgentExecution.investigation_id == investigation_id,
            AgentExecution.agent_name == "Company Verification Agent"))
        verification = db.scalar(select(VerificationRecord).where(
            VerificationRecord.id == investigation_id))
        print({"id": investigation_id, "input_url": verification.original_input if verification else None,
               "page_text_chars": len(verification.extracted_content or "") if verification else 0})
        for agent_name in ("Job Analysis Agent", "Web Research Agent", "Company Verification Agent"):
            agent = db.scalar(select(AgentExecution).where(
                AgentExecution.investigation_id == investigation_id,
                AgentExecution.agent_name == agent_name))
            result = agent.result or {} if agent else {}
            metadata = result.get("metadata", {})
            evidence = result.get("evidence", [])
            print({"agent": agent_name, "status": agent.status if agent else None,
                   "fields": metadata.get("extracted_fields"),
                   "job_status": metadata.get("job_listing_verification_status"),
                   "checks": metadata.get("job_listing_checks"),
                   "public_sources": [{"url": item.get("source_url"), "title": item.get("source_title"),
                                       "excerpt": (item.get("source_excerpt") or "")[:180]}
                                      for item in evidence if item.get("evidence_type") == "public_search"]})
