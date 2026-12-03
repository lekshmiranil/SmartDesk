import { AlertTriangle, CircleCheck, Clock, Pencil } from 'lucide-react'
import type { Priority, Sla, Status, Ticket } from '../types'
import { formatDate, formatDuration, statusLabel } from '../lib/format'

// One palette used by badges AND charts, so a colour always means the same thing.
export const PRIORITY_COLORS: Record<Priority, string> = {
  CRITICAL: '#dc2626',
  HIGH: '#ea580c',
  MEDIUM: '#ca8a04',
  LOW: '#94a3b8',
}
export const STATUS_COLORS: Record<Status, string> = {
  PENDING: '#64748b',
  IN_PROGRESS: '#2a5f9e',
  RESOLVED: '#16a34a',
}

const PRIORITY_CLASS: Record<Priority, string> = {
  CRITICAL: 'bg-red-600 text-white',
  HIGH: 'bg-orange-100 text-orange-800 ring-1 ring-inset ring-orange-300',
  MEDIUM: 'bg-yellow-50 text-yellow-800 ring-1 ring-inset ring-yellow-300',
  LOW: 'bg-slate-100 text-slate-600 ring-1 ring-inset ring-slate-300',
}
const STATUS_CLASS: Record<Status, string> = {
  PENDING: 'bg-slate-100 text-slate-700 ring-1 ring-inset ring-slate-300',
  IN_PROGRESS: 'bg-navy-50 text-navy-700 ring-1 ring-inset ring-navy-200',
  RESOLVED: 'bg-green-50 text-green-700 ring-1 ring-inset ring-green-300',
}

const base = 'inline-flex items-center gap-1 whitespace-nowrap rounded px-2 py-0.5 text-xs font-semibold'

export function PriorityBadge({ priority, overridden }: { priority: Priority; overridden?: boolean }) {
  return (
    <span className="inline-flex items-center gap-1">
      <span className={`${base} ${PRIORITY_CLASS[priority]}`}>{priority}</span>
      {overridden && (
        <span title="Priority manually overridden by an employee" aria-label="Priority overridden">
          <Pencil size={12} className="text-slate-500" />
        </span>
      )}
    </span>
  )
}

export function StatusBadge({ status }: { status: Status }) {
  return <span className={`${base} ${STATUS_CLASS[status]}`}>{statusLabel(status)}</span>
}

/** SLA indicator. Always text + icon (never colour alone): "Respond in 12m", "Resolve overdue 3h", "SLA met". */
export function SlaBadge({ sla }: { sla: Sla }) {
  const title = `Response due ${formatDate(sla.response_due_at)} (${sla.response_target_hours}h target) · ` +
    `Resolution due ${formatDate(sla.resolution_due_at)} (${sla.resolution_target_hours}h target) · 24/7 clock`

  if (sla.active_clock === null) {  // ticket is resolved: no clock running
    return sla.state === 'MET'
      ? <span className={`${base} bg-green-50 text-green-700 ring-1 ring-inset ring-green-300`} title={title}><CircleCheck size={12} /> SLA met</span>
      : <span className={`${base} bg-red-50 text-red-700 ring-1 ring-inset ring-red-300`} title={title}><AlertTriangle size={12} /> SLA missed</span>
  }
  const verb = sla.active_clock === 'RESPONSE' ? 'Respond' : 'Resolve'
  const remaining = sla.active_remaining_hours ?? 0
  if (sla.state === 'BREACHED') {
    return (
      <span className={`${base} bg-red-50 text-red-700 ring-1 ring-inset ring-red-400`} title={title}>
        <AlertTriangle size={12} /> {verb} overdue {formatDuration(-remaining)}
      </span>
    )
  }
  if (sla.state === 'AT_RISK') {
    return (
      <span className={`${base} bg-amber-50 text-amber-800 ring-1 ring-inset ring-amber-300`} title={title}>
        <Clock size={12} /> {verb} in {formatDuration(remaining)} · at risk
      </span>
    )
  }
  return (
    <span className={`${base} bg-slate-50 text-slate-600 ring-1 ring-inset ring-slate-200`} title={title}>
      <Clock size={12} /> {verb} in {formatDuration(remaining)}
    </span>
  )
}

export function EscalationBadge({ ticket }: { ticket: Ticket }) {
  if (!ticket.is_escalated) return null
  return (
    <span
      className={`${base} bg-red-50 text-red-700 ring-1 ring-inset ring-red-300`}
      title={`Open ${formatDuration(ticket.open_hours)}; escalation threshold is ${ticket.escalation_threshold_hours}h`}
    >
      <AlertTriangle size={12} /> Escalated
    </span>
  )
}
