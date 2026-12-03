import { useEffect, useState } from 'react'
import { AlarmClock, AlertOctagon, Hourglass, Inbox, ListChecks, Loader, ShieldCheck, Siren, Timer } from 'lucide-react'
import { api } from '../api/client'
import { BarList, DonutChart } from '../components/Charts'
import { CompactTicketList } from '../components/CompactTicketList'
import { PRIORITY_COLORS, STATUS_COLORS } from '../components/Badges'
import { StatCard } from '../components/StatCard'
import { formatDuration, statusLabel } from '../lib/format'
import type { DashboardStats, Priority, Status } from '../types'

const card = 'rounded-lg border border-slate-200 bg-white shadow-sm'

export function Dashboard({ onOpen, version }: { onOpen: (id: number) => void; version: number }) {
  const [stats, setStats] = useState<DashboardStats | null>(null)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    let cancelled = false
    const load = () =>
      api.dashboard()
        .then((s) => { if (!cancelled) { setStats(s); setError(null) } })
        .catch((e: Error) => { if (!cancelled) setError(e.message) })
    load()
    const timer = setInterval(load, 30_000) // keep the board live without manual refresh
    return () => { cancelled = true; clearInterval(timer) }
  }, [version])

  if (error && !stats) return <p role="alert" className="rounded-md border border-red-200 bg-red-50 p-4 text-sm text-red-700">{error}</p>
  if (!stats) return <p className="text-sm text-slate-500">Loading dashboard…</p>

  return (
    <div className="space-y-6">
      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-5">
        <StatCard label="Total requests" value={stats.total} icon={Inbox} hint={`${stats.resolved} resolved`} />
        <StatCard
          label="Critical requests" value={stats.critical_open} icon={AlertOctagon} tone="danger"
          hint={`open · ${stats.critical_total} critical in total`}
        />
        <StatCard label="Pending" value={stats.pending} icon={Loader} hint="not started" />
        <StatCard label="In progress" value={stats.in_progress} icon={ListChecks} hint="being handled" />
        <StatCard label="Unresolved" value={stats.unresolved} icon={Timer} hint="pending + in progress" />
      </div>

      <div className={`${card} flex flex-wrap items-center gap-x-8 gap-y-2 px-4 py-3 text-sm`}>
        <span className="flex items-center gap-2">
          <Siren size={16} className={stats.escalated ? 'text-red-600' : 'text-slate-400'} />
          <strong className={stats.escalated ? 'text-red-700' : ''}>{stats.escalated}</strong>
          <span className="text-slate-600">escalated (critical open &gt; {stats.escalation_threshold_hours}h)</span>
        </span>
        <span className="text-slate-600">Oldest open request: <strong className="text-slate-900">{formatDuration(stats.oldest_open_hours)}</strong></span>
        <span className="text-slate-600">Avg. resolution time: <strong className="text-slate-900">{formatDuration(stats.avg_resolution_hours)}</strong></span>
      </div>

      <div className="grid gap-4 sm:grid-cols-3" aria-label="SLA summary">
        <StatCard
          label="SLA overdue" value={stats.sla_overdue} icon={AlarmClock} tone={stats.sla_overdue > 0 ? 'danger' : 'default'}
          hint="open tickets past a response or resolution deadline"
        />
        <StatCard label="SLA at risk" value={stats.sla_at_risk} icon={Hourglass} hint="final stretch before a deadline" />
        <StatCard
          label="SLA compliance" icon={ShieldCheck}
          value={stats.sla_compliance_pct === null ? '-' : `${stats.sla_compliance_pct}%`}
          hint="resolved tickets that met response and resolution targets (24/7 clock)"
        />
      </div>

      <div className="grid gap-4 lg:grid-cols-3">
        <section className={`${card} p-4`}>
          <h2 className="mb-4 text-sm font-semibold text-slate-900">Priority distribution</h2>
          <DonutChart
            centerLabel="requests"
            data={stats.priority_distribution.map((b) => ({ label: b.key, value: b.count, color: PRIORITY_COLORS[b.key as Priority] }))}
          />
        </section>
        <section className={`${card} p-4`}>
          <h2 className="mb-4 text-sm font-semibold text-slate-900">Status distribution</h2>
          <BarList
            data={stats.status_distribution.map((b) => ({ label: statusLabel(b.key), value: b.count, color: STATUS_COLORS[b.key as Status] }))}
          />
        </section>
        <section className={`${card} p-4`}>
          <h2 className="mb-4 text-sm font-semibold text-slate-900">Requests by category</h2>
          <BarList data={stats.category_distribution.slice(0, 6).map((b) => ({ label: b.key, value: b.count, color: '#1d4a7e' }))} />
        </section>
      </div>

      <div className="grid gap-4 lg:grid-cols-2">
        <section className={`${card} overflow-hidden border-red-200`}>
          <h2 className="flex items-center gap-2 border-b border-red-200 bg-red-50 px-4 py-3 text-sm font-semibold text-red-800">
            <AlertOctagon size={16} /> Critical requests requiring immediate attention
          </h2>
          <CompactTicketList tickets={stats.needs_attention} onOpen={onOpen} empty="No unresolved critical requests." />
        </section>
        <section className={`${card} overflow-hidden`}>
          <h2 className="border-b border-slate-200 px-4 py-3 text-sm font-semibold text-slate-900">Recent customer requests</h2>
          <CompactTicketList tickets={stats.recent} onOpen={onOpen} />
        </section>
      </div>
    </div>
  )
}
