"""Dashboard, chat, users/activity and config endpoints."""
from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import config
from ..database import get_db
from ..models import User
from ..schemas import ChatRequest, ChatResponse, DashboardStats, EventOut, UserOut, WorkloadReport
from ..services import dashboard_service, workload_service
from ..services.chat.engine import engine
from ..services.priority import CATEGORIES

router = APIRouter()


@router.get("/dashboard/stats", response_model=DashboardStats, tags=["dashboard"])
def dashboard_stats(db: Session = Depends(get_db)):
    return dashboard_service.get_stats(db)


@router.get("/workload", response_model=WorkloadReport, tags=["workload"], summary="Open tickets per employee")
def workload(db: Session = Depends(get_db)):
    return workload_service.get_workload(db)


@router.post("/chat", response_model=ChatResponse, tags=["chat"], summary="Ask SmartDesk Assistant a question")
def chat(body: ChatRequest, db: Session = Depends(get_db)):
    return engine.answer(db, body.message)


@router.get("/users", response_model=list[UserOut], tags=["users"])
def list_users(db: Session = Depends(get_db)):
    return list(db.scalars(select(User).order_by(User.id)))


@router.get("/activity", response_model=list[EventOut], tags=["admin"], summary="Recent ticket changes (audit log)")
def activity(limit: int = 30, db: Session = Depends(get_db)):
    return dashboard_service.recent_activity(db, max(1, min(limit, 100)))


@router.get("/config", tags=["system"], summary="Values the UI needs (categories, thresholds)")
def app_config():
    return {
        "categories": CATEGORIES,
        "escalation_critical_hours": config.ESCALATION_CRITICAL_HOURS,
        "escalation_high_hours": config.ESCALATION_HIGH_HOURS,
        # SLA targets in hours, straight from config (so the UI never hard-codes them).
        "sla_policy": {p: {"response_hours": r, "resolution_hours": s} for p, (r, s) in config.SLA_POLICY.items()},
        "sla_at_risk_fraction": config.SLA_AT_RISK_FRACTION,
        "sla_clock": config.SLA_CLOCK,  # "24x7": calendar hours, no business-hours calendar
    }


@router.get("/health", tags=["system"])
def health(db: Session = Depends(get_db)):
    db.execute(select(1))
    return {"status": "ok"}
