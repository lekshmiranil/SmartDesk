import { useEffect, useState } from 'react'
import { AlertTriangle, Users } from 'lucide-react'
import { api } from '../api/client'
import { PRIORITY_COLORS } from '../components/Badges'
import { formatDuration, roleLabel } from '../lib/format'
import type { Priority, WorkloadReport, WorkloadRow } from '../types'

const card = 'rounded-lg border border-slate-200 bg-white shadow-sm'
const PRIORITIES: Priority[] = ['CRITICAL', 'HIGH', 'MEDIUM', 'LOW']

const LOAD_STYLE = {
  HIGH: 'bg-red-50 text-red-700 ring-1 ring-inset ring-red-300',
  NORMAL: 'bg-slate-100 text-slate-600 ring-1 ring-inset ring-slate-300',
  LOW: 'bg-green-50 text-green-700 ring-1 ring-inset ring-green-300',
} as const

/** Stacked bar of open tickets by priority; the numbers are in the tooltip and the table. */
function PriorityMix({ row }: { row: WorkloadRow }) {
  const parts: Record<Priority, number> = {
    CRITICAL: row.critical_open, HIGH: row.high_open, MEDIUM: row.medium_open, LOW: row.low_open,
  }
  if (row.open === 0) return <span className="text-xs text-slate-400">no open tickets</span>
  const title = PRIORITIES.map((p) => `${p}: ${parts[p]}`).join(' · ')
  return (
    <div className="flex h-3 w-40 overflow-hidden rounded bg-slate-100" title={title} role="img" aria-label={title}>
      {PRIORITIES.map((p) => parts[p] > 0 && (
        <div key={p} style={{ width: `${(parts[p] / row.open) * 100}%`, background: PRIORITY_COLORS[p] }} />
      ))}
    </div>
  )
}

export function Workload({
  version, onViewTickets,
}: {
  version: number
  onViewTickets: (assignee: string) => void // 'unassigned' or a user id
}) {
  const [data, setData] = useState<WorkloadReport | null>(null)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    let cancelled = false
    api.workload()
      .then((d) => { if (!cancelled) { setData(d); setError(null) } })
      .catch((e: Error) => { if (!cancelled) setError(e.message) })
    return () => { cancelled = true }
  }, [version])

  if (error && !data) return <p role="alert" className="rounded-md border border-red-200 bg-red-50 p-4 text-sm text-red-700">{error}</p>
  if (!data) return <p className="text-sm text-slate-500">Loading workload…</p>

  const th = 'whitespace-nowrap px-3 py-2.5 text-left text-xs font-semibold uppercase tracking-wide text-slate-500'
  const num = 'px-3 py-3 tabular-nums text-slate-700'
  const u = data.unassigned

  const renderRow = (r: WorkloadRow) => (
    <tr key={r.user_id ?? 'unassigned'} className={r.user_id === null ? 'bg-slate-50' : ''}>
      <td className="px-3 py-3">
        <p className="font-medium text-slate-900">{r.name}</p>
        <p className="text-xs text-slate-500">{r.role ? roleLabel(r.role) : 'Awaiting assignment'}</p>
      </td>
      <td className={`${num} font-semibold`}>
        {r.open} <span className="text-xs font-normal text-slate-400">({r.share_pct}%)</span>
      </td>
      <td className={num}>{r.pending}</td>
      <td className={num}>{r.in_progress}</td>
      <td className="px-3 py-3"><PriorityMix row={r} /></td>
      <td className={num}>
        {r.critical_open > 0 ? <span className="font-semibold text-red-700">{r.critical_open}</span> : 0}
      </td>
      <td className={num}>
        {r.sla_overdue > 0
          ? <span className="inline-flex items-center gap-1 font-semibold text-red-700"><AlertTriangle size={12} /> {r.sla_overdue}</span>
          : 0}
      </td>
      <td className={num}>{formatDuration(r.oldest_open_hours)}</td>
      <td className="px-3 py-3">
        {r.load && (
          <span className={`inline-flex rounded px-2 py-0.5 text-xs font-semibold ${LOAD_STYLE[r.load]}`}>
            {r.load === 'HIGH' ? 'High load' : r.load === 'LOW' ? 'Low load' : 'Normal'}
          </span>
        )}
        {r.user_id === data.least_loaded_user_id && r.user_id !== null && (
          <span className="ml-2 text-xs text-slate-500">most capacity</span>
        )}
      </td>
      <td className="px-3 py-3 text-right">
        <button
          onClick={() => onViewTickets(r.user_id === null ? 'unassigned' : String(r.user_id))}
          className="rounded-md border border-slate-300 bg-white px-2.5 py-1 text-xs font-medium text-slate-700 hover:bg-slate-50"
        >
          {r.user_id === null ? 'Open queue' : 'View tickets'}
        </button>
      </td>
    </tr>
  )

  return (
    <div className="space-y-4">
      <div className="grid gap-4 sm:grid-cols-3">
        <div className={`${card} p-4`}>
          <p className="flex items-center gap-2 text-sm font-medium text-slate-500"><Users size={15} /> Open tickets</p>
          <p className="mt-2 text-3xl font-semibold tabular-nums text-slate-900">{data.total_open}</p>
          <p className="mt-1 text-xs text-slate-500">across {data.employees.length} employees + unassigned queue</p>
        </div>
        <div className={`${card} p-4`}>
          <p className="text-sm font-medium text-slate-500">Average per employee</p>
          <p className="mt-2 text-3xl font-semibold tabular-nums text-slate-900">{data.team_average_open}</p>
          <p className="mt-1 text-xs text-slate-500">&ldquo;High load&rdquo; = at least 1.5× average, &ldquo;Low&rdquo; = at most 0.5×</p>
        </div>
        <div className={`${card} p-4 ${u.critical_open > 0 ? 'border-red-300' : ''}`}>
          <p className="text-sm font-medium text-slate-500">Unassigned</p>
          <p className={`mt-2 text-3xl font-semibold tabular-nums ${u.critical_open > 0 ? 'text-red-700' : 'text-slate-900'}`}>{u.open}</p>
          <p className="mt-1 text-xs text-slate-500">{u.critical_open} critical · {u.sla_overdue} SLA overdue</p>
        </div>
      </div>

      <div className={`${card} overflow-x-auto`}>
        <table className="min-w-full divide-y divide-slate-200 text-sm">
          <thead className="bg-slate-50">
            <tr>
              <th className={th}>Employee</th><th className={th}>Open</th><th className={th}>Pending</th>
              <th className={th}>In progress</th><th className={th}>Priority mix</th><th className={th}>Critical</th>
              <th className={th}>SLA overdue</th><th className={th}>Oldest open</th><th className={th}>Load</th><th className={th} />
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100">
            {data.employees.map(renderRow)}
            {renderRow(u)}
          </tbody>
        </table>
      </div>

      <p className="text-xs text-slate-500">
        Workload counts open (pending + in progress) tickets. Use the ticket drawer to reassign: the dropdown shows each
        person&rsquo;s current load.
      </p>
    </div>
  )
}
