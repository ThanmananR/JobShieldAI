"""Read-only experience evidence summary from isolated real-JD records."""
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
    for investigation_id in range(1, 5):
        agent = db.scalar(select(AgentExecution).where(
            AgentExecution.investigation_id == investigation_id,
            AgentExecution.agent_name == "Job Analysis Agent"))
        result = agent.result or {} if agent else {}
        fields = (result.get("metadata") or {}).get("extracted_fields", {})
        quotes = [item.get("source_excerpt") for item in result.get("evidence", [])
                  if "experience" in item.get("statement", "").casefold()]
        print({"investigation": investigation_id, "experience": fields.get("experience"),
               "quotes": quotes[:4]})
