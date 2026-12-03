import { Clock } from 'lucide-react'
import type { Ticket } from '../types'
import { formatDuration } from '../lib/format'
import { EscalationBadge, PriorityBadge, SlaBadge, StatusBadge } from './Badges'

/** Compact clickable list used on the dashboard and in chat replies. */
export function CompactTicketList({
  tickets, onOpen, empty = 'Nothing to show.',
}: {
  tickets: Ticket[]
  onOpen: (id: number) => void
  empty?: string
}) {
  if (tickets.length === 0) return <p className="px-4 py-6 text-sm text-slate-500">{empty}</p>
  return (
    <ul className="divide-y divide-slate-100">
      {tickets.map((t) => (
        <li key={t.id}>
          <button
            onClick={() => onOpen(t.id)}
            className={`flex w-full items-start gap-3 px-4 py-3 text-left hover:bg-slate-50 focus:bg-slate-50 focus:outline-none ${
              t.priority === 'CRITICAL' && t.status !== 'RESOLVED' ? 'bg-red-50/60' : ''
            }`}
          >
            <div className="min-w-0 flex-1">
              <div className="flex flex-wrap items-center gap-2">
                <span className="font-mono text-xs text-slate-500">{t.ticket_number}</span>
                <PriorityBadge priority={t.priority} overridden={t.priority_overridden} />
                <StatusBadge status={t.status} />
                <EscalationBadge ticket={t} />
                {t.status !== 'RESOLVED' && <SlaBadge sla={t.sla} />}
              </div>
              <p className="mt-1 truncate text-sm font-medium text-slate-900">{t.subject}</p>
              <p className="truncate text-xs text-slate-500">
                {t.customer_name} · {t.category} · {t.assignee ? t.assignee.name : 'Unassigned'}
              </p>
            </div>
            {t.open_hours !== null && (
              <span className="flex shrink-0 items-center gap-1 text-xs text-slate-500" title="Time open">
                <Clock size={12} /> {formatDuration(t.open_hours)}
              </span>
            )}
          </button>
        </li>
      ))}
    </ul>
  )
}
