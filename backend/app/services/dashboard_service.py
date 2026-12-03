"""Dashboard statistics. Every number is an aggregate query against the database at request
time. Nothing is cached or hard-coded, so the dashboard always reflects the current data."""
from __future__ import annotations

from sqlalchemy import func, select
from sqlalchemy.orm import Session, joinedload

from .. import config
from ..models import Priority, Status, Ticket, TicketEvent, utcnow
from ..schemas import Bucket, DashboardStats
from . import sla
from . import ticket_service as ts


def _distribution(db: Session, column, order: list) -> list[Bucket]:
    rows = dict(db.execute(select(column, func.count(Ticket.id)).group_by(column)).all())
    # Always return every known bucket (even with 0) so charts keep a stable shape.
    return [Bucket(key=getattr(k, "value", k), count=rows.get(k, 0)) for k in order]


def get_stats(db: Session) -> DashboardStats:
    now = utcnow()
    by_status = dict(db.execute(select(Ticket.status, func.count(Ticket.id)).group_by(Ticket.status)).all())
    pending = by_status.get(Status.PENDING, 0)
    in_progress = by_status.get(Status.IN_PROGRESS, 0)
    resolved = by_status.get(Status.RESOLVED, 0)

    critical_total = db.scalar(select(func.count(Ticket.id)).where(Ticket.priority == Priority.CRITICAL)) or 0
    critical_open = db.scalar(
        select(func.count(Ticket.id)).where(Ticket.priority == Priority.CRITICAL, Ticket.status.in_(ts.OPEN_STATUSES))
    ) or 0
    escalated = db.scalar(select(func.count(Ticket.id)).where(ts.escalation_clause(now))) or 0
    breached_clause, at_risk_clause = sla.clauses(now)
    sla_overdue = db.scalar(select(func.count(Ticket.id)).where(breached_clause)) or 0
    sla_at_risk = db.scalar(select(func.count(Ticket.id)).where(at_risk_clause)) or 0

    oldest_open = db.scalar(select(func.min(Ticket.created_at)).where(Ticket.status.in_(ts.OPEN_STATUSES)))
    resolved_rows = db.execute(
        select(Ticket.created_at, Ticket.resolved_at).where(Ticket.status == Status.RESOLVED, Ticket.resolved_at.is_not(None))
    ).all()
    avg_res = (
        round(sum((r - c).total_seconds() for c, r in resolved_rows) / len(resolved_rows) / 3600, 1)
        if resolved_rows else None
    )

    recent = list(db.scalars(
        select(Ticket).options(joinedload(Ticket.assignee)).order_by(Ticket.created_at.desc()).limit(6)
    ).unique())
    attention = list(db.scalars(
        select(Ticket)
        .where(Ticket.priority == Priority.CRITICAL, Ticket.status.in_(ts.OPEN_STATUSES))
        .options(joinedload(Ticket.assignee))
        .order_by(Ticket.created_at.asc())
        .limit(6)
    ).unique())

    categories = [r[0] for r in db.execute(
        select(Ticket.category, func.count(Ticket.id)).group_by(Ticket.category).order_by(func.count(Ticket.id).desc())
    ).all()]

    return DashboardStats(
        total=sum(by_status.values()),
        critical_open=critical_open,
        critical_total=critical_total,
        pending=pending,
        in_progress=in_progress,
        unresolved=pending + in_progress,
        resolved=resolved,
        escalated=escalated,
        avg_resolution_hours=avg_res,
        oldest_open_hours=ts._hours(now - oldest_open) if oldest_open else None,
        escalation_threshold_hours=config.ESCALATION_CRITICAL_HOURS,
        sla_overdue=sla_overdue,
        sla_at_risk=sla_at_risk,
        sla_compliance_pct=sla.compliance_pct(db, now),
        priority_distribution=_distribution(db, Ticket.priority, list(Priority)),
        status_distribution=_distribution(db, Ticket.status, list(Status)),
        category_distribution=_distribution(db, Ticket.category, categories),
        recent=ts.serialize_many(db, recent, now),
        needs_attention=ts.serialize_many(db, attention, now),
        generated_at=now,
    )


def recent_activity(db: Session, limit: int = 30) -> list[TicketEvent]:
    return list(db.scalars(
        select(TicketEvent)
        .options(joinedload(TicketEvent.actor))
        .order_by(TicketEvent.created_at.desc(), TicketEvent.id.desc())
        .limit(limit)
    ).unique())
