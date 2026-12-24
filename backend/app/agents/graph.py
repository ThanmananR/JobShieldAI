import asyncio
import inspect
import operator
import time
from datetime import datetime, timezone
from typing import Annotated, TypedDict
from langgraph.graph import END, START, StateGraph
from sqlalchemy import select
from app.agents.extractors import EMAIL_RE, PHONE_RE, extract_job_fields, find_urls
from app.agents.specialists import company_verification, fraud_detection, job_analysis, offer_letter_analysis, recruiter_verification, risk_assessment, web_research
from app.agents.types import AgentResult
from app.core.config import settings
from app.database.session import SessionLocal
from app.models import AgentExecution, Investigation

AGENTS = ["Supervisor Agent", "Job Analysis Agent", "Company Verification Agent", "Recruiter Verification Agent",
          "Offer Letter Analysis Agent", "Web Research Agent", "Fraud Detection Agent", "Risk Assessment Agent"]


class InvestigationState(TypedDict, total=False):
    context: dict
    plan: list[str]
    results: Annotated[dict[str, dict], operator.ior]
    assessment: dict


def set_execution(investigation_id: int, agent_name: str, status: str, stage: str,
                  result: dict | None = None, error: str | None = None) -> None:
    now = datetime.now(timezone.utc)
    with SessionLocal() as db:
        row = db.scalar(select(AgentExecution).where(AgentExecution.investigation_id == investigation_id,
                                                      AgentExecution.agent_name == agent_name))
        if not row:
            return
        row.status = status
        row.stage = stage
        if status == "running":
            row.started_at = now
            row.finished_at = None
        if status in {"completed", "partial", "skipped", "unavailable", "failed"}:
            row.finished_at = now
            if row.started_at:
                row.duration_ms = max(0, int((now - row.started_at).total_seconds() * 1000))
        row.result = result
        row.error_message = error[:500] if error else None
        db.commit()


def select_agents(context: dict) -> list[str]:
    content = context.get("content", "")
    url_submission = context.get("input_type") == "url" and bool(context.get("url"))
    selected = []
    if content.strip():
        selected.extend(["Job Analysis Agent", "Fraud Detection Agent"])
    fields, _ = extract_job_fields(content)
    has_url = bool(context.get("url") or find_urls(content))
    company_name = str(context.get("company_name") or fields.get("company_name") or "").strip()
    if company_name or url_submission:
        selected.append("Company Verification Agent")
    if company_name or has_url:
        selected.append("Web Research Agent")
    useful_contact = bool(EMAIL_RE.search(content) or PHONE_RE.search(content) or fields.get("recruiter_name"))
    if useful_contact or company_name or url_submission:
        selected.extend(["Recruiter Verification Agent", "Web Research Agent"])
    if context.get("input_type") == "offer" or any(term in content.lower() for term in ("offer letter", "letter of employment", "employment offer")):
        selected.append("Offer Letter Analysis Agent")
    selected.append("Risk Assessment Agent")
    return list(dict.fromkeys(selected))


def build_investigation_graph(selected_agents: list[str]):
    graph = StateGraph(InvestigationState)

    def supervisor_plan(state: InvestigationState) -> dict:
        context = state["context"]
        text = context.get("content", "")
        plan = list(context["selected_agents"])
        fields, _ = extract_job_fields(text)
        company_name = str(context.get("company_name") or fields.get("company_name") or "").strip()
        url_submission = context.get("input_type") == "url" and bool(context.get("url"))
        if company_name and "Company Verification Agent" not in plan:
            plan.append("Company Verification Agent")
        if company_name and "Web Research Agent" not in plan:
            plan.append("Web Research Agent")
        if (company_name or EMAIL_RE.search(text) or PHONE_RE.search(text) or fields.get("recruiter_name")) and "Recruiter Verification Agent" not in plan:
            plan.append("Recruiter Verification Agent")
        if not company_name and not url_submission:
            plan = [name for name in plan if name != "Company Verification Agent"]
        selected = set(plan)
        for agent_name in AGENTS:
            if agent_name != "Supervisor Agent" and agent_name not in selected:
                summary = ("Company verification was skipped because no company name was supplied or extracted."
                           if agent_name == "Company Verification Agent" else
                           "The supervisor skipped this check because its required input was not available.")
                stage = "No company name available" if agent_name == "Company Verification Agent" else "Not relevant to available input"
                set_execution(context["investigation_id"], agent_name, "skipped", stage,
                              {"agent_name": agent_name, "status": "skipped", "summary": summary})
        set_execution(context["investigation_id"], "Supervisor Agent", "running", "Planning specialist checks", {"plan": plan, "mode": "evidence_first"})
        with SessionLocal() as db:
            item = db.get(Investigation, context["investigation_id"])
            if item:
                item.status = "running"
                item.started_at = datetime.now(timezone.utc)
                db.commit()
        return {"plan": plan}

    async def run_specialist(state: InvestigationState, name: str, function):
        context = state["context"]
        investigation_id = context["investigation_id"]
        set_execution(investigation_id, name, "running", "Investigating")
        started = time.perf_counter()
        try:
            if inspect.iscoroutinefunction(function):
                result = await function(context)
            else:
                result = await asyncio.to_thread(function, context)
            result_dict = result.as_dict()
            stage = "Insufficient Evidence" if result.metadata.get("verification_status") == "insufficient_evidence" else result.summary[:100]
            set_execution(investigation_id, name, result.status, stage, result_dict)
            return {"results": {name: result_dict}}
        except Exception as error:
            error_type = type(error).__name__
            failed = AgentResult(agent_name=name, status="failed", summary=f"This check could not complete ({error_type}). Other independent checks continued.")
            set_execution(investigation_id, name, "failed", "Check failed", failed.as_dict(), f"Specialist check failed ({error_type}).")
            return {"results": {name: failed.as_dict()}}

    async def job_node(state): return await run_specialist(state, "Job Analysis Agent", job_analysis)
    def context_with_research(state):
        context = dict(state["context"])
        web_result = state.get("results", {}).get("Web Research Agent")
        if web_result:
            context["research_evidence"] = web_result.get("evidence", [])
            context["research_status"] = web_result.get("metadata", {}).get("provider_status", "completed")
            context["research_was_attempted"] = True
        company_result = state.get("results", {}).get("Company Verification Agent")
        if company_result:
            context["company_verification_evidence"] = company_result.get("evidence", [])
        job_result = state.get("results", {}).get("Job Analysis Agent")
        if job_result:
            context["job_analysis_fields"] = job_result.get("metadata", {}).get("extracted_fields", {})
            context["job_analysis_evidence"] = job_result.get("evidence", [])
        return context

    async def company_node(state):
        context = context_with_research(state)
        return await run_specialist({**state, "context": context}, "Company Verification Agent", company_verification)
    async def recruiter_node(state):
        context = context_with_research(state)
        return await run_specialist({**state, "context": context}, "Recruiter Verification Agent", recruiter_verification)
    async def offer_node(state): return await run_specialist(state, "Offer Letter Analysis Agent", offer_letter_analysis)
    async def web_node(state):
        context = context_with_research(state)
        return await run_specialist({**state, "context": context}, "Web Research Agent", web_research)
    async def fraud_node(state): return await run_specialist(state, "Fraud Detection Agent", fraud_detection)

    async def risk_node(state: InvestigationState):
        investigation_id = state["context"]["investigation_id"]
        set_execution(investigation_id, "Risk Assessment Agent", "running", "Scoring cited findings")
        assessment = await asyncio.to_thread(risk_assessment, state.get("results", {}), state["context"].get("content", ""))
        result = {"agent_name": "Risk Assessment Agent", "status": "completed", "summary": assessment["summary"], "findings": assessment["unique_findings"],
                  "evidence": [], "metadata": {"risk_score": assessment["risk_score"], "risk_category": assessment["risk_category"],
                                               "confidence": assessment["confidence"], "evidence_coverage": assessment["evidence_coverage"],
                                               "score_breakdown": assessment["score_breakdown"]}}
        set_execution(investigation_id, "Risk Assessment Agent", "completed", "Risk assessment ready", result)
        return {"assessment": assessment}

    def supervisor_finalize(state: InvestigationState):
        context = state["context"]
        summary = state.get("assessment", {}).get("summary", "The specialist results were consolidated.")
        results = state.get("results", {})
        findings = [finding for result in results.values() for finding in result.get("findings", [])]
        completed = sum(result.get("status") == "completed" for result in results.values())
        partial = sum(result.get("status") == "partial" for result in results.values())
        unavailable = sum(result.get("status") == "unavailable" for result in results.values())
        set_execution(context["investigation_id"], "Supervisor Agent", "completed", "Report consolidated",
                      {"agent_name": "Supervisor Agent", "status": "completed", "summary": summary,
                       "findings": findings, "metadata": {"workflow": "LangGraph", "agents_collected": list(results),
                           "findings_consolidated": len(findings), "completed": completed, "partial": partial,
                           "unavailable": unavailable, "skipped": len(AGENTS) - 1 - len(results)}})
        return {}

    graph.add_node("supervisor_plan", supervisor_plan)
    node_by_agent = {"Job Analysis Agent": ("job_analysis", job_node), "Company Verification Agent": ("company_verification", company_node),
                     "Recruiter Verification Agent": ("recruiter_verification", recruiter_node), "Offer Letter Analysis Agent": ("offer_letter_analysis", offer_node),
                     "Web Research Agent": ("web_research", web_node), "Fraud Detection Agent": ("fraud_detection", fraud_node)}
    parallel_nodes = []
    for agent_name in selected_agents:
        if agent_name in node_by_agent:
            node_name, node = node_by_agent[agent_name]
            graph.add_node(node_name, node)
            parallel_nodes.append(node_name)
    graph.add_node("risk_assessment", risk_node)
    graph.add_node("supervisor_finalize", supervisor_finalize)
    graph.add_edge(START, "supervisor_plan")
    if parallel_nodes:
        selected_names = set(selected_agents)
        web_is_selected = "Web Research Agent" in selected_names
        research_dependents = {"company_verification", "recruiter_verification"}
        for node in parallel_nodes:
            if web_is_selected and (node in research_dependents or
                                    (node == "web_research" and "job_analysis" in parallel_nodes)):
                continue
            graph.add_edge("supervisor_plan", node)
        if web_is_selected:
            if "web_research" in parallel_nodes and "job_analysis" in parallel_nodes:
                graph.add_edge("job_analysis", "web_research")
            if "company_verification" in parallel_nodes:
                if "job_analysis" in parallel_nodes:
                    graph.add_edge(["web_research", "job_analysis"], "company_verification")
                else:
                    graph.add_edge("web_research", "company_verification")
            if "recruiter_verification" in parallel_nodes:
                dependencies = ["web_research"]
                if "job_analysis" in parallel_nodes:
                    dependencies.append("job_analysis")
                if "company_verification" in parallel_nodes:
                    dependencies.append("company_verification")
                graph.add_edge(dependencies, "recruiter_verification")
        graph.add_edge(parallel_nodes, "risk_assessment")
    else:
        graph.add_edge("supervisor_plan", "risk_assessment")
    graph.add_edge("risk_assessment", "supervisor_finalize")
    graph.add_edge("supervisor_finalize", END)
    return graph.compile()
