import { useEffect, useState } from 'react'
import { ChevronLeft, ChevronRight, Plus, Search } from 'lucide-react'
import { api } from '../api/client'
import { EscalationBadge, PriorityBadge, SlaBadge, StatusBadge } from '../components/Badges'
import { useCurrentUser } from '../context/UserContext'
import { formatDuration, formatShortDate } from '../lib/format'
import type { Priority, Status, TicketPage, TicketQuery } from '../types'

const PAGE_SIZE = 15
const control =
  'rounded-md border border-slate-300 bg-white px-3 py-2 text-sm focus:border-navy-600 focus:outline-none focus:ring-1 focus:ring-navy-600'

const SORTS: Record<string, Pick<TicketQuery, 'sort' | 'order'>> = {
  priority: { sort: 'priority', order: 'desc' },
  newest: { sort: 'created_at', order: 'desc' },
  oldest: { sort: 'created_at', order: 'asc' },
  updated: { sort: 'updated_at', order: 'desc' },
}

export function Tickets({
  onOpen, onNew, categories, version, initialAssignee,
}: {
  onOpen: (id: number) => void
  onNew: () => void
  categories: string[]
  version: number
  initialAssignee?: string // 'unassigned' or a user id, e.g. from a Team Workload link
}) {
  const { user, users } = useCurrentUser()
  const isAgent = user.role === 'AGENT'

  const [search, setSearch] = useState('')
  const [debounced, setDebounced] = useState('')
  const [priority, setPriority] = useState<Priority | ''>('')
  const [status, setStatus] = useState<Status | ''>('')
  const [category, setCategory] = useState('')
  const [assignee, setAssignee] = useState<string>(initialAssignee ?? (isAgent ? String(user.id) : 'all'))
  const [sortKey, setSortKey] = useState('priority')
  const [slaFilter, setSlaFilter] = useState<'' | 'breached' | 'at_risk'>('')
  const [page, setPage] = useState(1)
  const [data, setData] = useState<TicketPage | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [loading, setLoading] = useState(false)

  useEffect(() => {
    const t = setTimeout(() => setDebounced(search), 300)
    return () => clearTimeout(t)
  }, [search])

  useEffect(() => setPage(1), [debounced, priority, status, category, assignee, sortKey, slaFilter])

  useEffect(() => {
    let cancelled = false
    setLoading(true)
    const query: TicketQuery = {
      q: debounced || undefined,
      priority: priority || undefined,
      status: status || undefined,
      category: category || undefined,
      assignee_id: assignee !== 'all' && assignee !== 'unassigned' ? Number(assignee) : undefined,
      unassigned: assignee === 'unassigned',
      sla: slaFilter || undefined,
      ...SORTS[sortKey],
      page,
      page_size: PAGE_SIZE,
    }
    api.tickets(query)
      .then((d) => { if (!cancelled) { setData(d); setError(null) } })
      .catch((e: Error) => { if (!cancelled) setError(e.message) })
      .finally(() => { if (!cancelled) setLoading(false) })
    return () => { cancelled = true }
  }, [debounced, priority, status, category, assignee, sortKey, slaFilter, page, version])

  const totalPages = data ? Math.max(1, Math.ceil(data.total / data.page_size)) : 1
  const th = 'whitespace-nowrap px-3 py-2.5 text-left text-xs font-semibold uppercase tracking-wide text-slate-500'

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center gap-2">
        <div className="relative min-w-56 flex-1">
          <Search size={16} className="pointer-events-none absolute left-3 top-2.5 text-slate-400" />
          <input
            className={`${control} w-full pl-9`} placeholder="Search customer, subject, description or ticket ID…"
            value={search} onChange={(e) => setSearch(e.target.value)} aria-label="Search requests"
          />
        </div>
        <select className={control} value={priority} onChange={(e) => setPriority(e.target.value as Priority | '')} aria-label="Filter by priority">
          <option value="">All priorities</option>
          {(['CRITICAL', 'HIGH', 'MEDIUM', 'LOW'] as Priority[]).map((p) => <option key={p}>{p}</option>)}
        </select>
        <select className={control} value={status} onChange={(e) => setStatus(e.target.value as Status | '')} aria-label="Filter by status">
          <option value="">All statuses</option>
          <option value="PENDING">Pending</option>
          <option value="IN_PROGRESS">In progress</option>
          <option value="RESOLVED">Resolved</option>
        </select>
        <select className={control} value={category} onChange={(e) => setCategory(e.target.value)} aria-label="Filter by category">
          <option value="">All categories</option>
          {categories.map((c) => <option key={c}>{c}</option>)}
        </select>
        <select className={control} value={slaFilter} onChange={(e) => setSlaFilter(e.target.value as '' | 'breached' | 'at_risk')} aria-label="Filter by SLA">
          <option value="">Any SLA</option>
          <option value="breached">SLA overdue</option>
          <option value="at_risk">SLA at risk</option>
        </select>
        <select className={control} value={assignee} onChange={(e) => setAssignee(e.target.value)} aria-label="Filter by assignee">
          <option value="all">Everyone</option>
          <option value="unassigned">Unassigned queue</option>
          {users.filter((u) => u.role !== 'ADMIN').map((u) => (
            <option key={u.id} value={u.id}>{u.id === user.id ? `${u.name} (me)` : u.name}</option>
          ))}
        </select>
        <select className={control} value={sortKey} onChange={(e) => setSortKey(e.target.value)} aria-label="Sort">
          <option value="priority">Sort: Priority (urgent first)</option>
          <option value="newest">Sort: Newest first</option>
          <option value="oldest">Sort: Oldest first</option>
          <option value="updated">Sort: Recently updated</option>
        </select>
        <button onClick={onNew} className="inline-flex items-center gap-1.5 rounded-md bg-navy-800 px-3 py-2 text-sm font-medium text-white hover:bg-navy-900">
          <Plus size={16} /> New request
        </button>
      </div>

      {error && <p role="alert" className="rounded-md border border-red-200 bg-red-50 p-3 text-sm text-red-700">{error}</p>}

      <div className={`overflow-x-auto rounded-lg border border-slate-200 bg-white shadow-sm ${loading ? 'opacity-70' : ''}`}>
        <table className="min-w-full divide-y divide-slate-200 text-sm">
          <thead className="bg-slate-50">
            <tr>
              <th className={th}>Ticket</th><th className={th}>Customer</th><th className={th}>Subject</th>
              <th className={th}>Category</th><th className={th}>Priority</th><th className={th}>Status</th>
              <th className={th}>SLA</th><th className={th}>Assigned to</th><th className={th}>Open for</th>
              <th className={th}>Created</th><th className={th}>Updated</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100">
            {data?.items.map((t) => {
              const critical = t.priority === 'CRITICAL' && t.status !== 'RESOLVED'
              return (
                <tr
                  key={t.id} onClick={() => onOpen(t.id)} tabIndex={0}
                  onKeyDown={(e) => e.key === 'Enter' && onOpen(t.id)}
                  className={`cursor-pointer align-top hover:bg-slate-50 focus:bg-slate-50 focus:outline-none ${critical ? 'bg-red-50/70' : ''}`}
                >
                  <td className="whitespace-nowrap px-3 py-3 font-mono text-xs text-slate-600" style={critical ? { boxShadow: 'inset 4px 0 0 #dc2626' } : undefined}>
                    {t.ticket_number}
                  </td>
                  <td className="whitespace-nowrap px-3 py-3 text-slate-900">{t.customer_name}</td>
                  <td className="min-w-64 max-w-sm px-3 py-3">
                    <p className="font-medium text-slate-900">{t.subject}</p>
                    <p className="line-clamp-2 text-xs text-slate-500">{t.description}</p>
                  </td>
                  <td className="whitespace-nowrap px-3 py-3 text-slate-600">{t.category}</td>
                  <td className="whitespace-nowrap px-3 py-3"><PriorityBadge priority={t.priority} overridden={t.priority_overridden} /></td>
                  <td className="px-3 py-3">
                    <div className="flex flex-col items-start gap-1"><StatusBadge status={t.status} /><EscalationBadge ticket={t} /></div>
                  </td>
                  <td className="px-3 py-3"><SlaBadge sla={t.sla} /></td>
                  <td className="whitespace-nowrap px-3 py-3 text-slate-600">{t.assignee?.name ?? <span className="text-slate-400">Unassigned</span>}</td>
                  <td className="whitespace-nowrap px-3 py-3 tabular-nums text-slate-600">
                    {t.status === 'RESOLVED' ? <span className="text-green-700">Resolved</span> : formatDuration(t.open_hours)}
                  </td>
                  <td className="whitespace-nowrap px-3 py-3 text-xs text-slate-500">{formatShortDate(t.created_at)}</td>
                  <td className="whitespace-nowrap px-3 py-3 text-xs text-slate-500">{formatShortDate(t.updated_at)}</td>
                </tr>
              )
            })}
            {data && data.items.length === 0 && (
              <tr><td colSpan={11} className="px-3 py-10 text-center text-slate-500">No requests match these filters.</td></tr>
            )}
            {!data && !error && <tr><td colSpan={11} className="px-3 py-10 text-center text-slate-500">Loading…</td></tr>}
          </tbody>
        </table>
      </div>

      {data && (
        <div className="flex items-center justify-between text-sm text-slate-600">
          <span>{data.total} request{data.total === 1 ? '' : 's'}</span>
          <div className="flex items-center gap-2">
            <button className="rounded border border-slate-300 bg-white p-1.5 disabled:opacity-40" disabled={page <= 1} onClick={() => setPage(page - 1)} aria-label="Previous page"><ChevronLeft size={16} /></button>
            <span>Page {page} of {totalPages}</span>
            <button className="rounded border border-slate-300 bg-white p-1.5 disabled:opacity-40" disabled={page >= totalPages} onClick={() => setPage(page + 1)} aria-label="Next page"><ChevronRight size={16} /></button>
          </div>
        </div>
      )}
    </div>
  )
}
