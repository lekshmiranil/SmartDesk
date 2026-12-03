"""Ticket business logic: querying, creation, lifecycle transitions, overrides, assignment.

Routes call these functions; nothing here knows about HTTP. Every change writes a
TicketEvent so there is a full audit trail ("who changed what, when, and why").
"""
from __future__ import annotations

import re
from dataclasses import asdict, dataclass, field
from datetime import datetime, timedelta

from sqlalchemy import and_, case, func, or_, select
from sqlalchemy.orm import Session, joinedload

from .. import config
from ..models import Priority, Role, Status, Ticket, TicketEvent, User, utcnow
from ..schemas import SlaOut, TicketCreate, TicketDetail, TicketOut
from . import priority as priority_engine
from . import sla
from .errors import InvalidOperation, NotFoundError

# Allowed lifecycle moves: PENDING -> IN_PROGRESS -> RESOLVED (plus step back / reopen).
ALLOWED_TRANSITIONS: dict[Status, set[Status]] = {
    Status.PENDING: {Status.IN_PROGRESS},
    Status.IN_PROGRESS: {Status.RESOLVED, Status.PENDING},
    Status.RESOLVED: {Status.IN_PROGRESS},  # reopen
}
OPEN_STATUSES = (Status.PENDING, Status.IN_PROGRESS)

PRIORITY_RANK = case(
    {Priority.CRITICAL: 0, Priority.HIGH: 1, Priority.MEDIUM: 2, Priority.LOW: 3},
    value=Ticket.priority,
)


# ----------------------------------------------------------------- filtering / searching ---
@dataclass
class TicketFilters:
    q: str | None = None
    priorities: list[Priority] = field(default_factory=list)
    statuses: list[Status] = field(default_factory=list)
    category: str | None = None
    assignee_id: int | None = None
    unassigned: bool = False
    unresolved_only: bool = False
    escalated_only: bool = False
    sla: str | None = None  # "breached" | "at_risk" (open tickets only; see services/sla.py)


def escalation_clause(now: datetime | None = None):
    """SQL condition: open tickets that breached their escalation threshold."""
    now = now or utcnow()
    clauses = [
        and_(
            Ticket.priority == Priority.CRITICAL,
            Ticket.created_at <= now - timedelta(hours=config.ESCALATION_CRITICAL_HOURS),
        )
    ]
    if config.ESCALATION_HIGH_HOURS > 0:
        clauses.append(
            and_(
                Ticket.priority == Priority.HIGH,
                Ticket.created_at <= now - timedelta(hours=config.ESCALATION_HIGH_HOURS),
            )
        )
    return and_(Ticket.status.in_(OPEN_STATUSES), or_(*clauses))


def _escape_like(s: str) -> str:
    return s.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def apply_filters(stmt, f: TicketFilters):
    if f.q and f.q.strip():
        q = f.q.strip()
        like = f"%{_escape_like(q.lower())}%"
        conds = [
            func.lower(Ticket.customer_name).like(like, escape="\\"),
            func.lower(Ticket.customer_email).like(like, escape="\\"),
            func.lower(Ticket.subject).like(like, escape="\\"),
            func.lower(Ticket.description).like(like, escape="\\"),
            func.lower(Ticket.category).like(like, escape="\\"),
        ]
        m = re.fullmatch(r"(?:sd-?)?0*(\d+)", q, re.I)  # "SD-00012", "sd12" or "12" -> ticket id
        if m:
            conds.append(Ticket.id == int(m.group(1)))
        stmt = stmt.where(or_(*conds))
    if f.priorities:
        stmt = stmt.where(Ticket.priority.in_(f.priorities))
    if f.statuses:
        stmt = stmt.where(Ticket.status.in_(f.statuses))
    if f.unresolved_only:
        stmt = stmt.where(Ticket.status.in_(OPEN_STATUSES))
    if f.category:
        stmt = stmt.where(Ticket.category == f.category)
    if f.assignee_id is not None:
        stmt = stmt.where(Ticket.assigned_to_id == f.assignee_id)
    if f.unassigned:
        stmt = stmt.where(Ticket.assigned_to_id.is_(None))
    if f.escalated_only:
        stmt = stmt.where(escalation_clause())
    if f.sla:
        breached, at_risk = sla.clauses(utcnow())
        stmt = stmt.where(breached if f.sla == "breached" else at_risk)
    return stmt


def _order_by(sort: str, order: str):
    """`priority` sort = most severe first, open before resolved, longest-waiting first.
    `order=asc|desc` flips the direction for created/updated sorts."""
    if sort == "priority":
        direction = (lambda c: c.asc()) if order == "desc" else (lambda c: c.desc())
        # order=desc -> most severe first (rank ascending). Resolved always sink to the bottom.
        resolved_last = case((Ticket.status == Status.RESOLVED, 1), else_=0)
        return [resolved_last, direction(PRIORITY_RANK), Ticket.created_at.asc()]
    column = {"created_at": Ticket.created_at, "updated_at": Ticket.updated_at}.get(sort)
    if column is None:
        raise InvalidOperation("sort must be one of: priority, created_at, updated_at")
    return [column.desc() if order == "desc" else column.asc(), Ticket.id.desc()]


def list_tickets(
    db: Session,
    filters: TicketFilters,
    sort: str = "priority",
    order: str = "desc",
    page: int = 1,
    page_size: int = 25,
) -> tuple[list[Ticket], int]:
    total = db.scalar(apply_filters(select(func.count(Ticket.id)), filters)) or 0
    stmt = (
        apply_filters(select(Ticket), filters)
        .options(joinedload(Ticket.assignee))
        .order_by(*_order_by(sort, order))
        .offset((page - 1) * page_size)
        .limit(page_size)
    )
    return list(db.scalars(stmt).unique()), total


def count_tickets(db: Session, filters: TicketFilters) -> int:
    return db.scalar(apply_filters(select(func.count(Ticket.id)), filters)) or 0


def longest_waiting(db: Session, filters: TicketFilters, limit: int) -> list[Ticket]:
    stmt = (
        apply_filters(select(Ticket), filters)
        .where(Ticket.status.in_(OPEN_STATUSES))
        .options(joinedload(Ticket.assignee))
        .order_by(Ticket.created_at.asc())
        .limit(limit)
    )
    return list(db.scalars(stmt).unique())


# ------------------------------------------------------------------------ read helpers ---
def get_ticket(db: Session, ticket_id: int) -> Ticket:
    ticket = db.scalar(
        select(Ticket)
        .where(Ticket.id == ticket_id)
        .options(joinedload(Ticket.assignee), joinedload(Ticket.events).joinedload(TicketEvent.actor))
    )
    if ticket is None:
        raise NotFoundError(f"Ticket {ticket_id} not found")
    return ticket


def get_user(db: Session, user_id: int | None) -> User | None:
    if user_id is None:
        return None
    user = db.get(User, user_id)
    if user is None:
        raise NotFoundError(f"User {user_id} not found")
    return user


# ------------------------------------------------------------------------- serializing ---
def _hours(delta: timedelta) -> float:
    return round(delta.total_seconds() / 3600, 1)


def escalation_threshold(priority: Priority) -> float | None:
    if priority == Priority.CRITICAL:
        return config.ESCALATION_CRITICAL_HOURS
    if priority == Priority.HIGH and config.ESCALATION_HIGH_HOURS > 0:
        return config.ESCALATION_HIGH_HOURS
    return None


def serialize(ticket: Ticket, now: datetime | None = None, first_response_at: datetime | None = None) -> TicketOut:
    """ORM -> API object, adding age/escalation/SLA derived from timestamps at read time.

    `first_response_at` must be supplied by the caller (see serialize_many / serialize_detail):
    it comes from the audit events and is needed for the SLA response clock."""
    now = now or utcnow()
    sla_info = sla.evaluate(
        ticket.priority, ticket.status, ticket.created_at, ticket.resolved_at, first_response_at, now
    )
    is_open = ticket.status != Status.RESOLVED
    open_hours = _hours(now - ticket.created_at) if is_open else None
    resolution_hours = (
        _hours(ticket.resolved_at - ticket.created_at) if ticket.resolved_at and not is_open else None
    )
    threshold = escalation_threshold(ticket.priority)
    out = TicketOut.model_validate(
        {
            **{c: getattr(ticket, c) for c in TicketOut.model_fields if hasattr(ticket, c)},
            "open_hours": open_hours,
            "resolution_hours": resolution_hours,
            "is_escalated": bool(is_open and threshold is not None and open_hours >= threshold),
            "escalation_threshold_hours": threshold,
            "sla": SlaOut(**asdict(sla_info)),
        }
    )
    return out


def serialize_many(db: Session, tickets: list[Ticket], now: datetime | None = None) -> list[TicketOut]:
    """Serialize a page of tickets with ONE grouped query for first-response times (no N+1)."""
    now = now or utcnow()
    first = sla.first_response_map(db, [t.id for t in tickets])
    return [serialize(t, now, first.get(t.id)) for t in tickets]


def serialize_detail(ticket: Ticket) -> TicketDetail:
    started = [e.created_at for e in ticket.events if e.field == "status" and e.new_value == Status.IN_PROGRESS.value]
    base = serialize(ticket, first_response_at=min(started) if started else None)
    # Timeline = chronological (oldest first). id breaks ties for events with identical timestamps.
    events = sorted(ticket.events, key=lambda e: (e.created_at, e.id))
    return TicketDetail(**base.model_dump(), events=events)


# --------------------------------------------------------------------------- mutations ---
def _log(db: Session, ticket: Ticket, field_: str, old, new, actor_id: int | None, note: str | None = None):
    db.add(
        TicketEvent(
            ticket=ticket,
            actor_id=actor_id,
            field=field_,
            old_value=None if old is None else str(getattr(old, "value", old)),
            new_value=None if new is None else str(getattr(new, "value", new)),
            note=note,
        )
    )


def create_ticket(db: Session, data: TicketCreate, actor_id: int | None = None) -> Ticket:
    assignee = get_user(db, data.assigned_to_id)
    if assignee and assignee.role == Role.ADMIN:
        raise InvalidOperation("Tickets cannot be assigned to an administrator")

    result = priority_engine.classify(data.subject, data.description, data.category)
    ticket = Ticket(
        customer_name=data.customer_name.strip(),
        customer_email=data.customer_email,
        subject=data.subject.strip(),
        description=data.description.strip(),
        category=data.category,
        priority=result.priority,
        system_priority=result.priority,
        priority_score=result.score,
        priority_reason=result.reason,
        status=Status.PENDING,
        assignee=assignee,
    )
    db.add(ticket)
    db.flush()
    _log(db, ticket, "created", None, result.priority, actor_id, f"Auto-classified {result.priority.value}")
    if assignee:  # keep the timeline complete: initial assignment is an event too
        _log(db, ticket, "assignee", None, assignee.name, actor_id, "Assigned on creation")
    db.commit()
    return get_ticket(db, ticket.id)


def update_status(
    db: Session, ticket_id: int, new_status: Status, resolution_notes: str | None, actor_id: int | None
) -> Ticket:
    """Only an explicit employee action reaches here: nothing in the app auto-resolves."""
    ticket = get_ticket(db, ticket_id)
    get_user(db, actor_id)
    if new_status == ticket.status:
        raise InvalidOperation(f"Ticket is already {new_status.value}")
    if new_status not in ALLOWED_TRANSITIONS[ticket.status]:
        allowed = ", ".join(s.value for s in ALLOWED_TRANSITIONS[ticket.status])
        raise InvalidOperation(f"Cannot move from {ticket.status.value} to {new_status.value}. Allowed: {allowed}")

    notes = (resolution_notes or "").strip()
    if new_status == Status.RESOLVED:
        if len(notes) < 5:
            raise InvalidOperation("Resolution notes (at least 5 characters) are required to resolve a ticket")
        ticket.resolution_notes = notes
        ticket.resolved_at = utcnow()
    else:
        ticket.resolved_at = None  # reopened / stepped back
        if notes:
            ticket.resolution_notes = notes

    _log(db, ticket, "status", ticket.status, new_status, actor_id, notes or None)
    ticket.status = new_status
    # Starting work with nobody assigned: the actor picks it up (if they are an assignable user).
    if new_status == Status.IN_PROGRESS and ticket.assigned_to_id is None and actor_id:
        actor = db.get(User, actor_id)
        if actor and actor.role != Role.ADMIN:
            ticket.assignee = actor
            _log(db, ticket, "assignee", None, actor.name, actor_id, "Auto-assigned on start of work")
    db.commit()
    return get_ticket(db, ticket_id)


def update_priority(db: Session, ticket_id: int, new_priority: Priority, reason: str, actor_id: int | None) -> Ticket:
    ticket = get_ticket(db, ticket_id)
    get_user(db, actor_id)
    if new_priority == ticket.priority:
        raise InvalidOperation(f"Ticket already has priority {new_priority.value}")
    _log(db, ticket, "priority", ticket.priority, new_priority, actor_id, reason.strip())
    ticket.priority = new_priority
    # Setting it back to the engine's recommendation clears the override flag.
    ticket.priority_overridden = new_priority != ticket.system_priority
    ticket.override_reason = reason.strip() if ticket.priority_overridden else None
    db.commit()
    return get_ticket(db, ticket_id)


def assign_ticket(db: Session, ticket_id: int, assignee_id: int | None, actor_id: int | None) -> Ticket:
    ticket = get_ticket(db, ticket_id)
    get_user(db, actor_id)
    assignee = get_user(db, assignee_id)
    if assignee and assignee.role == Role.ADMIN:
        raise InvalidOperation("Tickets cannot be assigned to an administrator")
    if (assignee.id if assignee else None) == ticket.assigned_to_id:
        raise InvalidOperation("Ticket is already assigned to that employee")
    _log(db, ticket, "assignee", ticket.assignee.name if ticket.assignee else None,
         assignee.name if assignee else None, actor_id)
    ticket.assignee = assignee
    db.commit()
    return get_ticket(db, ticket_id)
