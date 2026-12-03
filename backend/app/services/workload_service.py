"""Employee workload: how many open tickets each person carries, and how urgent they are.

One GROUP BY query over `tickets` (uses the existing (assigned_to_id, status) index). Nothing
new is stored. SLA-overdue counts reuse the exact SQL from services/sla.py, so they agree with
the dashboard and the per-ticket badges.

"Load" is relative, not an absolute capacity: HIGH = at least 1.5x the average open tickets of
the support agents, LOW = at most 0.5x. Admins are not assignable and are excluded. The
least-loaded suggestion (agents only) is a hint for the manager: assignment stays manual.
"""
from __future__ import annotations

from sqlalchemy import case, func, select
from sqlalchemy.orm import Session

from ..models import Priority, Role, Status, Ticket, User, utcnow
from ..schemas import WorkloadReport, WorkloadRow
from . import sla
from .ticket_service import OPEN_STATUSES, _hours

HIGH_LOAD_FACTOR = 1.5
LOW_LOAD_FACTOR = 0.5


def _count_if(condition):
    return func.coalesce(func.sum(case((condition, 1), else_=0)), 0)


def get_workload(db: Session) -> WorkloadReport:
    now = utcnow()
    is_open = Ticket.status.in_(OPEN_STATUSES)
    breached, _ = sla.clauses(now)

    rows = db.execute(
        select(
            Ticket.assigned_to_id,
            _count_if(is_open),
            _count_if(Ticket.status == Status.PENDING),
            _count_if(Ticket.status == Status.IN_PROGRESS),
            _count_if(is_open & (Ticket.priority == Priority.CRITICAL)),
            _count_if(is_open & (Ticket.priority == Priority.HIGH)),
            _count_if(is_open & (Ticket.priority == Priority.MEDIUM)),
            _count_if(is_open & (Ticket.priority == Priority.LOW)),
            _count_if(breached),
            func.min(case((is_open, Ticket.created_at))),
            _count_if(Ticket.status == Status.RESOLVED),
        ).group_by(Ticket.assigned_to_id)
    ).all()
    by_user = {r[0]: r[1:] for r in rows}

    people = list(db.scalars(select(User).where(User.role != Role.ADMIN).order_by(User.id)))
    # Agents are the team that carries tickets: the average and the suggestion are based on them,
    # so a manager with an empty queue neither skews the average nor gets suggested. (Managers are
    # still listed and can be assigned.) Falls back to everyone if there are no agents.
    pool = [u for u in people if u.role == Role.AGENT] or people
    total_open = sum(v[0] for v in by_user.values())
    average = (sum(by_user.get(u.id, (0,))[0] for u in pool) / len(pool)) if pool else 0.0

    def build(user_id: int | None, name: str, role: Role | None) -> WorkloadRow:
        o, pend, prog, crit, high, med, low, overdue, oldest, resolved = by_user.get(user_id, (0, 0, 0, 0, 0, 0, 0, 0, None, 0))
        load = None
        if user_id is not None:
            if average > 0 and o >= HIGH_LOAD_FACTOR * average:
                load = "HIGH"
            elif average > 0 and o <= LOW_LOAD_FACTOR * average:
                load = "LOW"
            else:
                load = "NORMAL"
        return WorkloadRow(
            user_id=user_id, name=name, role=role, open=o, pending=pend, in_progress=prog,
            critical_open=crit, high_open=high, medium_open=med, low_open=low, sla_overdue=overdue,
            oldest_open_hours=_hours(now - oldest) if oldest else None, resolved=resolved,
            share_pct=round(100 * o / total_open, 1) if total_open else 0.0, load=load,
        )

    employees = [build(u.id, u.name, u.role) for u in people]
    # Suggestion: fewest open tickets, then fewest critical, then name (deterministic).
    pool_ids = {u.id for u in pool}
    least = min((e for e in employees if e.user_id in pool_ids), key=lambda e: (e.open, e.critical_open, e.name), default=None)
    return WorkloadReport(
        employees=sorted(employees, key=lambda e: (-e.open, e.name)),
        unassigned=build(None, "Unassigned", None),
        total_open=total_open,
        team_average_open=round(average, 1),
        least_loaded_user_id=least.user_id if least else None,
    )
