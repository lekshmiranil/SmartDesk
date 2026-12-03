"""SLA tracking: priority-based response / resolution deadlines, remaining time, overdue state.

Nothing here is stored. Deadlines and states are derived at read time from data we already
have (created_at, resolved_at, priority and the audit events), so they can never go stale and
need no schema change. Targets come from `config.SLA_POLICY` (environment-overridable).

Definitions
    first response  the first time the ticket left PENDING (an employee started work). Taken
                    from the earliest `status -> IN_PROGRESS` audit event.
    response due    created_at + response target for the ticket's *current* priority
    resolution due  created_at + resolution target for the ticket's *current* priority
                    (so raising an old ticket to CRITICAL makes it overdue immediately, by design)

Clock: 24/7 calendar hours. Business hours, holidays and "waiting on customer" pauses are NOT
modelled in this prototype.

Per-clock state
    MET        completed within target          BREACHED   target missed (or already passed)
    ON_TRACK   running, plenty of time left     AT_RISK    running, < SLA_AT_RISK_FRACTION left
A ticket's overall `state` looks only at *clocks still running* (that is what needs action now).
A late first response stays visible on the ticket and in the compliance metric. Resolved
tickets are MET only if both clocks were met.

`evaluate()` is the Python truth; `clauses()` is the same logic as SQL so counts and filters
(dashboard, list endpoint, workload) agree with the per-ticket badges.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta

from sqlalchemy import and_, exists, func, not_, or_, select
from sqlalchemy.orm import Session

from .. import config
from ..models import Priority, Status, Ticket, TicketEvent

ON_TRACK, AT_RISK, BREACHED, MET = "ON_TRACK", "AT_RISK", "BREACHED", "MET"
_SEVERITY = {MET: 0, ON_TRACK: 1, AT_RISK: 2, BREACHED: 3}
_OPEN = (Status.PENDING, Status.IN_PROGRESS)


def targets(priority: Priority) -> tuple[float, float]:
    """(response_hours, resolution_hours). Read from config at call time so it is overridable."""
    return config.SLA_POLICY[priority.value]


@dataclass
class SlaInfo:
    state: str
    is_overdue: bool
    active_clock: str | None  # "RESPONSE" | "RESOLUTION": the most urgent running clock
    active_remaining_hours: float | None  # negative = overdue by that much
    response_target_hours: float
    response_due_at: datetime
    response_state: str
    first_response_at: datetime | None
    response_remaining_hours: float | None
    resolution_target_hours: float
    resolution_due_at: datetime
    resolution_state: str
    resolution_remaining_hours: float | None


def _hours(delta: timedelta) -> float:
    return delta.total_seconds() / 3600


def _running_state(remaining: float, window: float) -> str:
    if remaining < 0:
        return BREACHED
    if remaining < config.SLA_AT_RISK_FRACTION * window:
        return AT_RISK
    return ON_TRACK


def evaluate(
    priority: Priority,
    status: Status,
    created_at: datetime,
    resolved_at: datetime | None,
    first_response_at: datetime | None,
    now: datetime,
) -> SlaInfo:
    resp_h, resol_h = targets(priority)
    resp_due = created_at + timedelta(hours=resp_h)
    resol_due = created_at + timedelta(hours=resol_h)
    resolved = status == Status.RESOLVED
    resolved_time = (resolved_at or now) if resolved else None
    responded_at = first_response_at if first_response_at is not None else resolved_time  # resolved implies responded

    running: list[tuple[str, float, str]] = []  # (clock, remaining_hours, state)

    if responded_at is not None:
        resp_state, resp_remaining = (MET if responded_at <= resp_due else BREACHED), None
    else:
        resp_remaining = _hours(resp_due - now)
        resp_state = _running_state(resp_remaining, resp_h)
        running.append(("RESPONSE", resp_remaining, resp_state))

    if resolved_time is not None:
        resol_state, resol_remaining = (MET if resolved_time <= resol_due else BREACHED), None
    else:
        resol_remaining = _hours(resol_due - now)
        resol_state = _running_state(resol_remaining, resol_h)
        running.append(("RESOLUTION", resol_remaining, resol_state))

    if running:
        state = max((s for _, _, s in running), key=_SEVERITY.__getitem__)
        clock, remaining, _ = min(running, key=lambda r: r[1])  # soonest deadline
    else:
        state = MET if resp_state == MET and resol_state == MET else BREACHED
        clock, remaining = None, None

    def r2(v: float | None) -> float | None:
        return None if v is None else round(v, 2)

    return SlaInfo(
        state=state,
        is_overdue=bool(running) and state == BREACHED,
        active_clock=clock,
        active_remaining_hours=r2(remaining),
        response_target_hours=resp_h,
        response_due_at=resp_due,
        response_state=resp_state,
        first_response_at=first_response_at,
        response_remaining_hours=r2(resp_remaining),
        resolution_target_hours=resol_h,
        resolution_due_at=resol_due,
        resolution_state=resol_state,
        resolution_remaining_hours=r2(resol_remaining),
    )


# ------------------------------------------------------------------------------ DB helpers ---
def _started_work():
    return and_(TicketEvent.field == "status", TicketEvent.new_value == Status.IN_PROGRESS.value)


def first_response_map(db: Session, ticket_ids: list[int]) -> dict[int, datetime]:
    """ticket_id -> first time it moved to IN_PROGRESS. One grouped query for a whole page."""
    if not ticket_ids:
        return {}
    rows = db.execute(
        select(TicketEvent.ticket_id, func.min(TicketEvent.created_at))
        .where(TicketEvent.ticket_id.in_(ticket_ids), _started_work())
        .group_by(TicketEvent.ticket_id)
    ).all()
    return {tid: ts for tid, ts in rows}


def _no_response():
    return not_(exists().where(TicketEvent.ticket_id == Ticket.id, _started_work()))


def clauses(now: datetime):
    """SQL twins of evaluate(): (breached, at_risk) conditions over *open* tickets.

    breached: a running clock is past due        at_risk: not breached, but a running clock is
    in its final SLA_AT_RISK_FRACTION. The response clock runs only until work has started.
    """
    keep = 1 - config.SLA_AT_RISK_FRACTION
    breached_parts, risk_parts = [], []
    for p in Priority:
        resp_h, resol_h = targets(p)

        def before(hours: float):
            return Ticket.created_at < now - timedelta(hours=hours)

        breached_parts.append(and_(Ticket.priority == p, or_(before(resol_h), and_(_no_response(), before(resp_h)))))
        risk_parts.append(
            and_(Ticket.priority == p, or_(before(resol_h * keep), and_(_no_response(), before(resp_h * keep))))
        )
    is_open = Ticket.status.in_(_OPEN)
    breached = and_(is_open, or_(*breached_parts))
    at_risk = and_(is_open, not_(or_(*breached_parts)), or_(*risk_parts))
    return breached, at_risk


def compliance_pct(db: Session, now: datetime) -> float | None:
    """Share of RESOLVED tickets whose response AND resolution targets were both met."""
    first_resp = (
        select(func.min(TicketEvent.created_at))
        .where(TicketEvent.ticket_id == Ticket.id, _started_work())
        .correlate(Ticket)
        .scalar_subquery()
    )
    rows = db.execute(
        select(Ticket.priority, Ticket.status, Ticket.created_at, Ticket.resolved_at, first_resp)
        .where(Ticket.status == Status.RESOLVED)
    ).all()
    if not rows:
        return None
    met = sum(evaluate(p, s, c, r, f, now).state == MET for p, s, c, r, f in rows)
    return round(100 * met / len(rows), 1)
