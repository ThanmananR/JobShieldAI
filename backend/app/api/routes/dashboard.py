from datetime import date, timedelta
from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session
from app.api.deps import current_user
from app.database.session import get_db
from app.models import AgentExecution, AgentFinding, Investigation, SafetyAlert, User, VerificationRecord
from app.schemas.verification import VerificationResponse

router = APIRouter(prefix="/api/dashboard", tags=["dashboard"])


@router.get("/stats")
def dashboard_stats(db: Session = Depends(get_db), user: User = Depends(current_user)):
    base = select(func.count(VerificationRecord.id)).where(VerificationRecord.user_id == user.id)
    total = db.scalar(base) or 0
    pending = db.scalar(base.where(VerificationRecord.verification_status == "submitted")) or 0
    completed = db.scalar(base.where(VerificationRecord.verification_status == "completed")) or 0
    total_runs = db.scalar(select(func.count(Investigation.id)).where(Investigation.user_id == user.id)) or 0
    completed_runs = db.scalar(select(func.count(Investigation.id)).where(Investigation.user_id == user.id, Investigation.status == "completed")) or 0
    pending_runs = db.scalar(select(func.count(Investigation.id)).where(Investigation.user_id == user.id, Investigation.status.in_(["queued", "running"]))) or 0
    high = db.scalar(select(func.count(Investigation.id)).where(Investigation.user_id == user.id, Investigation.risk_category == "high_risk")) or 0
    critical = db.scalar(select(func.count(Investigation.id)).where(Investigation.user_id == user.id, Investigation.risk_category == "critical_risk")) or 0
    medium = db.scalar(select(func.count(Investigation.id)).where(Investigation.user_id == user.id, Investigation.risk_category == "medium_risk")) or 0
    low = db.scalar(select(func.count(Investigation.id)).where(Investigation.user_id == user.id, Investigation.risk_category == "low_risk")) or 0
    alerts = db.scalar(select(func.count(SafetyAlert.id)).where(SafetyAlert.user_id == user.id, SafetyAlert.resolved_at.is_(None))) or 0
    risk = high + critical
    return {"total_submissions": total, "completed_checks": completed, "pending_submissions": pending, "high_risk_cases": risk,
            "total_investigations": total_runs, "completed_investigations": completed_runs, "pending_investigations": pending_runs,
            "critical_risk_cases": critical, "medium_risk_cases": medium, "low_risk_cases": low, "active_safety_alerts": alerts}


@router.get("/recent", response_model=list[VerificationResponse])
def dashboard_recent(db: Session = Depends(get_db), user: User = Depends(current_user)):
    return db.scalars(select(VerificationRecord).where(VerificationRecord.user_id == user.id).order_by(VerificationRecord.created_at.desc()).limit(6)).all()


@router.get("/trend")
def dashboard_trend(days: int = Query(14, ge=7, le=90), db: Session = Depends(get_db), user: User = Depends(current_user)):
    start = date.today() - timedelta(days=days - 1)
    rows = db.execute(select(func.date(VerificationRecord.created_at), func.count(VerificationRecord.id))
                      .where(VerificationRecord.user_id == user.id, func.date(VerificationRecord.created_at) >= start)
                      .group_by(func.date(VerificationRecord.created_at))).all()
    counts = {str(day): count for day, count in rows}
    return [{"date": str(start + timedelta(days=offset)), "submissions": counts.get(str(start + timedelta(days=offset)), 0)} for offset in range(days)]


@router.get("/agent-stats")
def agent_stats(db: Session = Depends(get_db), user: User = Depends(current_user)):
    rows = db.execute(select(AgentExecution.agent_name, AgentExecution.status, func.count(AgentExecution.id))
                      .join(Investigation).where(Investigation.user_id == user.id)
                      .group_by(AgentExecution.agent_name, AgentExecution.status)).all()
    return [{"agent_name": name, "status": status, "count": count} for name, status, count in rows]


@router.get("/risk-distribution")
def risk_distribution(db: Session = Depends(get_db), user: User = Depends(current_user)):
    rows = db.execute(select(Investigation.risk_category, func.count(Investigation.id))
                      .where(Investigation.user_id == user.id)
                      .group_by(Investigation.risk_category)).all()
    return [{"category": category, "count": count} for category, count in rows]
