// Mirrors the backend Pydantic schemas (backend/app/schemas.py).
export type Priority = 'CRITICAL' | 'HIGH' | 'MEDIUM' | 'LOW'
export type Status = 'PENDING' | 'IN_PROGRESS' | 'RESOLVED'
export type Role = 'AGENT' | 'MANAGER' | 'ADMIN'

export interface User {
  id: number
  name: string
  email: string
  role: Role
}

export interface TicketEvent {
  id: number
  ticket_id: number
  ticket_number: string | null
  field: 'created' | 'status' | 'priority' | 'assignee'
  old_value: string | null
  new_value: string | null
  note: string | null
  created_at: string
  actor: User | null
}

export type SlaState = 'ON_TRACK' | 'AT_RISK' | 'BREACHED' | 'MET'

// Derived on the server (backend/app/services/sla.py). Hours < 0 mean overdue. 24/7 clock.
export interface Sla {
  state: SlaState
  is_overdue: boolean
  active_clock: 'RESPONSE' | 'RESOLUTION' | null
  active_remaining_hours: number | null
  response_target_hours: number
  response_due_at: string
  response_state: SlaState
  first_response_at: string | null
  response_remaining_hours: number | null
  resolution_target_hours: number
  resolution_due_at: string
  resolution_state: SlaState
  resolution_remaining_hours: number | null
}

export interface Ticket {
  id: number
  ticket_number: string
  customer_name: string
  customer_email: string
  subject: string
  description: string
  category: string
  priority: Priority
  system_priority: Priority
  priority_score: number
  priority_reason: string
  priority_overridden: boolean
  override_reason: string | null
  status: Status
  assignee: User | null
  resolution_notes: string | null
  created_at: string
  updated_at: string
  resolved_at: string | null
  open_hours: number | null
  resolution_hours: number | null
  is_escalated: boolean
  escalation_threshold_hours: number | null
  sla: Sla
}

export interface TicketDetail extends Ticket {
  events: TicketEvent[]
}

export interface TicketPage {
  items: Ticket[]
  total: number
  page: number
  page_size: number
}

export interface Bucket {
  key: string
  count: number
}

export interface DashboardStats {
  total: number
  critical_open: number
  critical_total: number
  pending: number
  in_progress: number
  unresolved: number
  resolved: number
  escalated: number
  avg_resolution_hours: number | null
  oldest_open_hours: number | null
  escalation_threshold_hours: number
  sla_overdue: number
  sla_at_risk: number
  sla_compliance_pct: number | null
  priority_distribution: Bucket[]
  status_distribution: Bucket[]
  category_distribution: Bucket[]
  recent: Ticket[]
  needs_attention: Ticket[]
  generated_at: string
}

export interface WorkloadRow {
  user_id: number | null // null = unassigned queue
  name: string
  role: Role | null
  open: number
  pending: number
  in_progress: number
  critical_open: number
  high_open: number
  medium_open: number
  low_open: number
  sla_overdue: number
  oldest_open_hours: number | null
  resolved: number
  share_pct: number
  load: 'HIGH' | 'NORMAL' | 'LOW' | null
}

export interface WorkloadReport {
  employees: WorkloadRow[]
  unassigned: WorkloadRow
  total_open: number
  team_average_open: number
  least_loaded_user_id: number | null
}

export interface ChatResponse {
  understood: boolean
  intent: string
  answer: string
  filters: string[]
  count: number | null
  tickets: Ticket[]
  suggestions: string[]
}

export interface AppConfig {
  categories: string[]
  escalation_critical_hours: number
  escalation_high_hours: number
  sla_policy: Record<Priority, { response_hours: number; resolution_hours: number }>
  sla_at_risk_fraction: number
  sla_clock: string
}

export interface TicketQuery {
  q?: string
  priority?: Priority
  status?: Status
  category?: string
  assignee_id?: number
  unassigned?: boolean
  unresolved_only?: boolean
  sla?: 'breached' | 'at_risk'
  sort?: 'priority' | 'created_at' | 'updated_at'
  order?: 'asc' | 'desc'
  page?: number
  page_size?: number
}

export interface NewTicket {
  customer_name: string
  customer_email: string
  subject: string
  description: string
  category: string
  assigned_to_id?: number | null
}
