"""Read-only compact risk evidence inspection for isolated E2E records."""
import os
import sys
from dotenv import dotenv_values
from sqlalchemy import select
from sqlalchemy.engine import make_url

root = os.path.dirname(os.path.dirname(__file__))
sys.path.insert(0, root)
app_url = dotenv_values(os.path.join(root, ".env"))["DATABASE_URL"]
test_url = make_url(app_url).set(database="jobshield_test_codex_bd543940b8").render_as_string(hide_password=False)
os.environ["DATABASE_URL"] = test_url
os.environ["TEST_DATABASE_URL"] = test_url

from app.database.session import SessionLocal
from app.models import AgentExecution

with SessionLocal() as db:
    for investigation_id in range(1, 6):
        risk = db.scalar(select(AgentExecution).where(
            AgentExecution.investigation_id == investigation_id,
            AgentExecution.agent_name == "Risk Assessment Agent"))
        job = db.scalar(select(AgentExecution).where(
            AgentExecution.investigation_id == investigation_id,
            AgentExecution.agent_name == "Job Analysis Agent"))
        findings = ((risk.result or {}).get("findings", []) if risk else [])
        print({"investigation": investigation_id,
               "risk_score": (risk.result or {}).get("metadata", {}).get("risk_score") if risk else None,
               "job_status": job.status if job else None,
               "job_llm_status": (job.result or {}).get("metadata", {}).get("llm_status") if job else None,
               "findings": [{"label": item.get("label"), "detail": item.get("detail"),
                             "evidence": (item.get("evidence") or "")[:180]}
                            for item in findings]} )
