"""Ticket endpoints. Routes only translate HTTP <-> service calls; rules live in services/."""
from typing import Literal

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import Priority, Status
from ..schemas import AssignUpdate, PriorityUpdate, StatusUpdate, TicketCreate, TicketDetail, TicketPage
from ..services import ticket_service as ts

router = APIRouter(prefix="/tickets", tags=["tickets"])

SortField = Literal["priority", "created_at", "updated_at"]


def _page(db: Session, filters: ts.TicketFilters, sort: str, order: str, page: int, page_size: int) -> TicketPage:
    items, total = ts.list_tickets(db, filters, sort, order, page, page_size)
    return TicketPage(items=ts.serialize_many(db, items), total=total, page=page, page_size=page_size)


@router.get("", response_model=TicketPage, summary="List tickets (search, filter, sort, paginate)")
def list_tickets(
    q: str | None = Query(None, max_length=100, description="Search name, email, subject, description, category or ticket id"),
    priority: list[Priority] | None = Query(None),
    status: list[Status] | None = Query(None),
    category: str | None = None,
    assignee_id: int | None = None,
    unassigned: bool = False,
    unresolved_only: bool = False,
    escalated_only: bool = False,
    sla: Literal["breached", "at_risk"] | None = Query(None, description="Open tickets with an overdue / at-risk SLA clock"),
    sort: SortField = "priority",
    order: Literal["asc", "desc"] = "desc",
    page: int = Query(1, ge=1),
    page_size: int = Query(25, ge=1, le=100),
    db: Session = Depends(get_db),
):
    filters = ts.TicketFilters(
        q=q, priorities=priority or [], statuses=status or [], category=category, assignee_id=assignee_id,
        unassigned=unassigned, unresolved_only=unresolved_only, escalated_only=escalated_only, sla=sla,
    )
    return _page(db, filters, sort, order, page, page_size)


# Declared before "/{ticket_id}" so "unresolved" is not parsed as an id.
@router.get("/unresolved", response_model=TicketPage, summary="All tickets not yet RESOLVED")
def unresolved_tickets(
    priority: list[Priority] | None = Query(None),
    assignee_id: int | None = None,
    escalated_only: bool = False,
    page: int = Query(1, ge=1),
    page_size: int = Query(25, ge=1, le=100),
    db: Session = Depends(get_db),
):
    filters = ts.TicketFilters(
        priorities=priority or [], assignee_id=assignee_id, unresolved_only=True, escalated_only=escalated_only
    )
    return _page(db, filters, "priority", "desc", page, page_size)


@router.post("", response_model=TicketDetail, status_code=201, summary="Create a ticket (auto-prioritised)")
def create_ticket(body: TicketCreate, db: Session = Depends(get_db)):
    return ts.serialize_detail(ts.create_ticket(db, body))


@router.get("/{ticket_id}", response_model=TicketDetail, summary="Full ticket details with history")
def get_ticket(ticket_id: int, db: Session = Depends(get_db)):
    return ts.serialize_detail(ts.get_ticket(db, ticket_id))


@router.patch("/{ticket_id}/status", response_model=TicketDetail, summary="Move a ticket through its lifecycle")
def update_status(ticket_id: int, body: StatusUpdate, db: Session = Depends(get_db)):
    return ts.serialize_detail(ts.update_status(db, ticket_id, body.status, body.resolution_notes, body.actor_id))


@router.patch("/{ticket_id}/priority", response_model=TicketDetail, summary="Manually override priority (reason required)")
def update_priority(ticket_id: int, body: PriorityUpdate, db: Session = Depends(get_db)):
    return ts.serialize_detail(ts.update_priority(db, ticket_id, body.priority, body.reason, body.actor_id))


@router.patch("/{ticket_id}/assign", response_model=TicketDetail, summary="Assign or unassign an employee")
def assign_ticket(ticket_id: int, body: AssignUpdate, db: Session = Depends(get_db)):
    return ts.serialize_detail(ts.assign_ticket(db, ticket_id, body.assignee_id, body.actor_id))
