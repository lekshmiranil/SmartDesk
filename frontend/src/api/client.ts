// The ONLY place the UI talks to the backend. All data lives in SQLite behind FastAPI.
import type {
  AppConfig, ChatResponse, DashboardStats, NewTicket, Priority, Status,
  TicketDetail, TicketEvent, TicketPage, TicketQuery, User, WorkloadReport,
} from '../types'

const BASE = '/api'

export class ApiError extends Error {
  status: number
  constructor(message: string, status: number) {
    super(message)
    this.status = status
  }
}

// FastAPI returns {detail: "text"} for domain errors and {detail: [{loc,msg}]} for validation errors.
function errorMessage(body: unknown, fallback: string): string {
  const detail = (body as { detail?: unknown } | null)?.detail
  if (typeof detail === 'string') return detail
  if (Array.isArray(detail)) {
    return detail
      .map((d: { loc?: (string | number)[]; msg?: string }) => `${(d.loc ?? []).slice(1).join('.')}: ${d.msg ?? 'invalid'}`)
      .join('; ')
  }
  return fallback
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  let res: Response
  try {
    res = await fetch(BASE + path, {
      headers: { 'Content-Type': 'application/json' },
      ...init,
    })
  } catch {
    throw new ApiError('Cannot reach the SmartDesk server. Is the backend running on port 8000?', 0)
  }
  if (!res.ok) {
    const body = await res.json().catch(() => null)
    throw new ApiError(errorMessage(body, `Request failed (${res.status})`), res.status)
  }
  return res.json() as Promise<T>
}

function qs(params: object): string {
  const sp = new URLSearchParams()
  for (const [k, v] of Object.entries(params)) {
    if (v !== undefined && v !== null && v !== '' && v !== false) sp.set(k, String(v))
  }
  const s = sp.toString()
  return s ? `?${s}` : ''
}

const patch = <T>(path: string, body: unknown) =>
  request<T>(path, { method: 'PATCH', body: JSON.stringify(body) })

export const api = {
  config: () => request<AppConfig>('/config'),
  users: () => request<User[]>('/users'),
  activity: (limit = 40) => request<TicketEvent[]>(`/activity?limit=${limit}`),
  dashboard: () => request<DashboardStats>('/dashboard/stats'),
  workload: () => request<WorkloadReport>('/workload'),
  tickets: (query: TicketQuery) => request<TicketPage>(`/tickets${qs(query)}`),
  ticket: (id: number) => request<TicketDetail>(`/tickets/${id}`),
  createTicket: (data: NewTicket) =>
    request<TicketDetail>('/tickets', { method: 'POST', body: JSON.stringify(data) }),
  setStatus: (id: number, status: Status, resolution_notes: string | undefined, actor_id: number) =>
    patch<TicketDetail>(`/tickets/${id}/status`, { status, resolution_notes, actor_id }),
  setPriority: (id: number, priority: Priority, reason: string, actor_id: number) =>
    patch<TicketDetail>(`/tickets/${id}/priority`, { priority, reason, actor_id }),
  assign: (id: number, assignee_id: number | null, actor_id: number) =>
    patch<TicketDetail>(`/tickets/${id}/assign`, { assignee_id, actor_id }),
  chat: (message: string) =>
    request<ChatResponse>('/chat', { method: 'POST', body: JSON.stringify({ message }) }),
}
