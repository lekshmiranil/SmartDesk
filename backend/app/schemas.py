"""Pydantic schemas = the API contract. They validate input and shape output; they hold no logic."""
from datetime import datetime

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator

from .models import Priority, Role, Status
from .services.priority import CATEGORIES


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    name: str
    email: str
    role: Role


class TicketCreate(BaseModel):
    customer_name: str = Field(min_length=2, max_length=120)
    customer_email: EmailStr
    subject: str = Field(min_length=3, max_length=200)
    description: str = Field(min_length=10, max_length=5000)
    category: str
    assigned_to_id: int | None = None

    @field_validator("category")
    @classmethod
    def valid_category(cls, v: str) -> str:
        if v not in CATEGORIES:
            raise ValueError(f"category must be one of: {', '.join(CATEGORIES)}")
        return v


class StatusUpdate(BaseModel):
    status: Status
    resolution_notes: str | None = Field(default=None, max_length=5000)
    actor_id: int | None = None


class PriorityUpdate(BaseModel):
    priority: Priority
    reason: str = Field(min_length=5, max_length=1000, description="Why the engine's recommendation is being overridden")
    actor_id: int | None = None


class AssignUpdate(BaseModel):
    assignee_id: int | None = None  # null = unassign
    actor_id: int | None = None


class SlaOut(BaseModel):
    """Derived SLA view of a ticket (see services/sla.py). 24/7 clock; remaining < 0 = overdue."""
    state: str  # ON_TRACK | AT_RISK | BREACHED | MET
    is_overdue: bool
    active_clock: str | None  # RESPONSE | RESOLUTION: the most urgent clock still running
    active_remaining_hours: float | None
    response_target_hours: float
    response_due_at: datetime
    response_state: str
    first_response_at: datetime | None
    response_remaining_hours: float | None
    resolution_target_hours: float
    resolution_due_at: datetime
    resolution_state: str
    resolution_remaining_hours: float | None


class TicketOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    ticket_number: str
    customer_name: str
    customer_email: str
    subject: str
    description: str
    category: str
    priority: Priority
    system_priority: Priority
    priority_score: float
    priority_reason: str
    priority_overridden: bool
    override_reason: str | None
    status: Status
    assignee: UserOut | None
    resolution_notes: str | None
    created_at: datetime
    updated_at: datetime
    resolved_at: datetime | None
    # Derived at read time (never stored, so they can't go stale):
    open_hours: float | None  # how long it has been open; null once resolved
    resolution_hours: float | None
    is_escalated: bool
    escalation_threshold_hours: float | None
    sla: SlaOut


class EventOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    ticket_id: int
    ticket_number: str | None = None
    field: str
    old_value: str | None
    new_value: str | None
    note: str | None
    created_at: datetime
    actor: UserOut | None


class TicketDetail(TicketOut):
    events: list[EventOut]


class TicketPage(BaseModel):
    items: list[TicketOut]
    total: int
    page: int
    page_size: int


class Bucket(BaseModel):
    key: str
    count: int


class DashboardStats(BaseModel):
    total: int
    critical_open: int
    critical_total: int
    pending: int
    in_progress: int
    unresolved: int
    resolved: int
    escalated: int
    avg_resolution_hours: float | None
    oldest_open_hours: float | None
    escalation_threshold_hours: float
    sla_overdue: int  # open tickets with a running SLA clock past its deadline
    sla_at_risk: int  # open tickets with a running clock in its final stretch
    sla_compliance_pct: float | None  # % of resolved tickets that met BOTH targets
    priority_distribution: list[Bucket]
    status_distribution: list[Bucket]
    category_distribution: list[Bucket]
    recent: list[TicketOut]
    needs_attention: list[TicketOut]
    generated_at: datetime


class WorkloadRow(BaseModel):
    user_id: int | None  # null = the unassigned queue
    name: str
    role: Role | None
    open: int
    pending: int
    in_progress: int
    critical_open: int
    high_open: int
    medium_open: int
    low_open: int
    sla_overdue: int
    oldest_open_hours: float | None
    resolved: int
    share_pct: float  # share of ALL open tickets
    load: str | None  # HIGH | NORMAL | LOW relative to the team average (null for the unassigned queue)


class WorkloadReport(BaseModel):
    employees: list[WorkloadRow]
    unassigned: WorkloadRow
    total_open: int
    team_average_open: float
    least_loaded_user_id: int | None  # suggestion only; assignment stays a human decision


class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=500)


class ChatResponse(BaseModel):
    understood: bool
    intent: str
    answer: str
    filters: list[str]
    count: int | None = None
    tickets: list[TicketOut] = []
    suggestions: list[str] = []
