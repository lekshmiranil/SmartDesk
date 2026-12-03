import { useCallback, useEffect, useState } from 'react'
import {
  AlertTriangle, CircleCheck, CirclePause, CirclePlay, CirclePlus, Flag, History, Info, Loader2, Timer, UserCheck, X,
} from 'lucide-react'
import type { LucideIcon } from 'lucide-react'
import { api } from '../api/client'
import { useCurrentUser } from '../context/UserContext'
import { formatDate, formatDuration, formatElapsed, hoursBetween, statusLabel } from '../lib/format'
import type { Priority, SlaState, Status, TicketDetail, WorkloadReport } from '../types'
import { EscalationBadge, PriorityBadge, StatusBadge } from './Badges'

const PRIORITIES: Priority[] = ['CRITICAL', 'HIGH', 'MEDIUM', 'LOW']

const label = 'block text-xs font-semibold uppercase tracking-wide text-slate-500'
const input =
  'mt-1 w-full rounded-md border border-slate-300 bg-white px-3 py-2 text-sm focus:border-navy-600 focus:outline-none focus:ring-1 focus:ring-navy-600'
const btn =
  'inline-flex items-center justify-center gap-1.5 rounded-md px-3 py-2 text-sm font-medium disabled:cursor-not-allowed disabled:opacity-50'
const primary = `${btn} bg-navy-800 text-white hover:bg-navy-900`
const secondary = `${btn} border border-slate-300 bg-white text-slate-700 hover:bg-slate-50`

function describeEvent(e: TicketDetail['events'][number]): string {
  const f = (v: string | null) => (v ? statusLabel(v) : 'none')
  switch (e.field) {
    case 'created': return `Ticket created, auto-classified ${e.new_value}`
    case 'status': return `Status: ${f(e.old_value)} → ${f(e.new_value)}`
    case 'priority': return `Priority: ${e.old_value} → ${e.new_value}`
    case 'assignee': return `Assigned: ${e.old_value ?? 'nobody'} → ${e.new_value ?? 'nobody'}`
  }
}

const SLA_STATE_STYLE: Record<SlaState, { text: string; cls: string }> = {
  MET: { text: 'Met', cls: 'text-green-700' },
  ON_TRACK: { text: 'On track', cls: 'text-slate-700' },
  AT_RISK: { text: 'At risk', cls: 'text-amber-700' },
  BREACHED: { text: 'Breached', cls: 'font-semibold text-red-700' },
}

function SlaRow({
  name, target, due, state, remaining, doneAt, doneLabel,
}: {
  name: string
  target: number
  due: string
  state: SlaState
  remaining: number | null
  doneAt: string | null
  doneLabel: string
}) {
  const s = SLA_STATE_STYLE[state]
  return (
    <div className="grid grid-cols-[7.5rem_1fr] gap-x-3 text-sm">
      <p className={label}>{name}</p>
      <div>
        <p>
          <span className={s.cls}>{s.text}</span>
          {remaining !== null && (
            <span className={remaining < 0 ? 'ml-2 font-semibold text-red-700' : 'ml-2 text-slate-600'}>
              {remaining < 0 ? `overdue by ${formatDuration(-remaining)}` : `${formatDuration(remaining)} left`}
            </span>
          )}
        </p>
        <p className="text-xs text-slate-500">
          Target {target}h · due {formatDate(due)}
          {doneAt && ` · ${doneLabel} ${formatDate(doneAt)}`}
        </p>
      </div>
    </div>
  )
}

// Icon + colour per event type (colour is secondary: the text always states what happened).
function eventIcon(e: TicketDetail['events'][number]): { icon: LucideIcon; tone: string } {
  switch (e.field) {
    case 'created': return { icon: CirclePlus, tone: 'bg-navy-50 text-navy-700' }
    case 'priority': return { icon: Flag, tone: 'bg-orange-50 text-orange-700' }
    case 'assignee': return { icon: UserCheck, tone: 'bg-slate-100 text-slate-700' }
    case 'status':
      if (e.new_value === 'RESOLVED') return { icon: CircleCheck, tone: 'bg-green-50 text-green-700' }
      if (e.new_value === 'IN_PROGRESS') return { icon: CirclePlay, tone: 'bg-navy-50 text-navy-700' }
      return { icon: CirclePause, tone: 'bg-slate-100 text-slate-600' }
  }
}

export function TicketDrawer({
  ticketId, onClose, onChanged,
}: {
  ticketId: number
  onClose: () => void
  onChanged: () => void
}) {
  const { user, users } = useCurrentUser()
  const canManage = user.role !== 'AGENT' // managers/admins re-assign and override priority
  const [ticket, setTicket] = useState<TicketDetail | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)
  const [resolving, setResolving] = useState(false)
  const [notes, setNotes] = useState('')
  const [newPriority, setNewPriority] = useState<Priority>('HIGH')
  const [priorityReason, setPriorityReason] = useState('')
  const [workload, setWorkload] = useState<WorkloadReport | null>(null)

  // Managers see each person's current load in the assignee dropdown (best-effort; hidden on failure).
  const refreshWorkload = useCallback(() => {
    if (user.role !== 'AGENT') api.workload().then(setWorkload).catch(() => undefined)
  }, [user.role])
  useEffect(refreshWorkload, [refreshWorkload, ticketId])

  useEffect(() => {
    let cancelled = false
    setTicket(null)
    setError(null)
    setResolving(false)
    setNotes('')
    setPriorityReason('')
    api.ticket(ticketId)
      .then((t) => { if (!cancelled) { setTicket(t); setNewPriority(t.priority) } })
      .catch((e: Error) => { if (!cancelled) setError(e.message) })
    return () => { cancelled = true }
  }, [ticketId])

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => e.key === 'Escape' && onClose()
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [onClose])

  // Runs a mutation, shows server-side validation errors inline, then refreshes lists.
  const run = useCallback(async (action: () => Promise<TicketDetail>) => {
    setBusy(true)
    setError(null)
    try {
      const updated = await action()
      setTicket(updated)
      setNewPriority(updated.priority)
      onChanged()
      refreshWorkload()
      return true
    } catch (e) {
      setError((e as Error).message)
      return false
    } finally {
      setBusy(false)
    }
  }, [onChanged, refreshWorkload])

  const changeStatus = (status: Status) => run(() => api.setStatus(ticketId, status, undefined, user.id))

  const resolve = async () => {
    if (await run(() => api.setStatus(ticketId, 'RESOLVED', notes, user.id))) {
      setResolving(false)
      setNotes('')
    }
  }

  const overridePriority = async (priority: Priority, reason: string) => {
    if (await run(() => api.setPriority(ticketId, priority, reason, user.id))) setPriorityReason('')
  }

  const assignable = users.filter((u) => u.role !== 'ADMIN')

  return (
    <div className="fixed inset-0 z-40 flex justify-end">
      <div className="absolute inset-0 bg-slate-900/40" onClick={onClose} aria-hidden />
      <aside
        className="relative flex h-full w-full max-w-xl flex-col overflow-y-auto bg-white shadow-xl"
        role="dialog" aria-label="Ticket details"
      >
        <header className="sticky top-0 z-10 flex items-start justify-between gap-3 border-b border-slate-200 bg-white px-5 py-4">
          <div className="min-w-0">
            <p className="font-mono text-xs text-slate-500">{ticket?.ticket_number ?? `#${ticketId}`}</p>
            <h2 className="text-lg font-semibold text-slate-900">{ticket?.subject ?? 'Loading…'}</h2>
          </div>
          <button onClick={onClose} className="rounded p-1 text-slate-500 hover:bg-slate-100" aria-label="Close">
            <X size={18} />
          </button>
        </header>

        {!ticket && !error && (
          <div className="flex flex-1 items-center justify-center text-slate-400"><Loader2 className="animate-spin" /></div>
        )}

        {error && (
          <div role="alert" className="mx-5 mt-4 flex gap-2 rounded-md border border-red-200 bg-red-50 p-3 text-sm text-red-700">
            <AlertTriangle size={16} className="mt-0.5 shrink-0" /> <span>{error}</span>
          </div>
        )}

        {ticket && (
          <div className="space-y-6 px-5 py-5">
            <div className="flex flex-wrap items-center gap-2">
              <PriorityBadge priority={ticket.priority} overridden={ticket.priority_overridden} />
              <StatusBadge status={ticket.status} />
              <EscalationBadge ticket={ticket} />
              <span className="rounded bg-slate-100 px-2 py-0.5 text-xs text-slate-600">{ticket.category}</span>
            </div>

            <dl className="grid grid-cols-2 gap-x-4 gap-y-3 text-sm">
              <div><dt className={label}>Customer</dt><dd>{ticket.customer_name}</dd></div>
              <div><dt className={label}>Email</dt><dd className="break-all">{ticket.customer_email}</dd></div>
              <div><dt className={label}>Created</dt><dd>{formatDate(ticket.created_at)}</dd></div>
              <div><dt className={label}>Last updated</dt><dd>{formatDate(ticket.updated_at)}</dd></div>
              <div>
                <dt className={label}>{ticket.status === 'RESOLVED' ? 'Time to resolve' : 'Open for'}</dt>
                <dd className={ticket.is_escalated ? 'font-semibold text-red-700' : ''}>
                  {formatDuration(ticket.status === 'RESOLVED' ? ticket.resolution_hours : ticket.open_hours)}
                </dd>
              </div>
              <div><dt className={label}>Assigned to</dt><dd>{ticket.assignee?.name ?? 'Unassigned'}</dd></div>
            </dl>

            <section>
              <h3 className={label}>Description</h3>
              <p className="mt-1 whitespace-pre-wrap text-sm text-slate-700">{ticket.description}</p>
            </section>

            {/* Explainability: why this priority, and what the engine originally recommended. */}
            <section className="rounded-lg border border-navy-100 bg-navy-50/60 p-4">
              <h3 className="flex items-center gap-1.5 text-sm font-semibold text-navy-900">
                <Info size={15} /> Why this priority?
              </h3>
              <p className="mt-2 text-sm text-slate-700">{ticket.priority_reason}</p>
              <p className="mt-2 text-xs text-slate-500">
                System recommendation: <strong>{ticket.system_priority}</strong> (score {ticket.priority_score})
              </p>
              {ticket.priority_overridden && (
                <p className="mt-2 rounded border border-yellow-300 bg-yellow-50 p-2 text-xs text-yellow-900">
                  <strong>Manually overridden to {ticket.priority}.</strong> Reason: {ticket.override_reason}
                </p>
              )}
            </section>

            <section className="rounded-lg border border-slate-200 p-4">
              <h3 className="flex items-center gap-1.5 text-sm font-semibold text-slate-900"><Timer size={15} /> SLA</h3>
              <div className="mt-3 space-y-3">
                <SlaRow
                  name="First response" target={ticket.sla.response_target_hours} due={ticket.sla.response_due_at}
                  state={ticket.sla.response_state} remaining={ticket.sla.response_remaining_hours}
                  doneAt={ticket.sla.first_response_at} doneLabel="Responded"
                />
                <SlaRow
                  name="Resolution" target={ticket.sla.resolution_target_hours} due={ticket.sla.resolution_due_at}
                  state={ticket.sla.resolution_state} remaining={ticket.sla.resolution_remaining_hours}
                  doneAt={ticket.resolved_at} doneLabel="Resolved"
                />
              </div>
              <p className="mt-3 text-xs text-slate-500">
                Targets follow the ticket's current priority ({ticket.priority}) and run on a 24/7 clock (calendar hours,
                not business hours). Changing the priority changes the deadlines.
              </p>
            </section>

            {ticket.resolution_notes && (
              <section>
                <h3 className={label}>Resolution notes</h3>
                <p className="mt-1 whitespace-pre-wrap rounded-md border border-green-200 bg-green-50 p-3 text-sm text-slate-700">
                  {ticket.resolution_notes}
                </p>
              </section>
            )}

            <section className="space-y-3 border-t border-slate-200 pt-5">
              <h3 className="text-sm font-semibold text-slate-900">Update ticket</h3>

              <div className="flex flex-wrap gap-2">
                {ticket.status === 'PENDING' && (
                  <button className={primary} disabled={busy} onClick={() => changeStatus('IN_PROGRESS')}>Start work</button>
                )}
                {ticket.status === 'IN_PROGRESS' && (
                  <>
                    <button className={primary} disabled={busy} onClick={() => setResolving(true)}>Resolve…</button>
                    <button className={secondary} disabled={busy} onClick={() => changeStatus('PENDING')}>Move back to pending</button>
                  </>
                )}
                {ticket.status === 'RESOLVED' && (
                  <button className={secondary} disabled={busy} onClick={() => changeStatus('IN_PROGRESS')}>Reopen</button>
                )}
              </div>

              {resolving && ticket.status === 'IN_PROGRESS' && (
                <div className="rounded-md border border-slate-200 p-3">
                  <label className={label} htmlFor="notes">Resolution notes (required)</label>
                  <textarea
                    id="notes" rows={3} className={input} value={notes} onChange={(e) => setNotes(e.target.value)}
                    placeholder="What was done to resolve this request?"
                  />
                  <div className="mt-2 flex gap-2">
                    <button className={primary} disabled={busy || notes.trim().length < 5} onClick={resolve}>Confirm resolved</button>
                    <button className={secondary} onClick={() => setResolving(false)}>Cancel</button>
                  </div>
                </div>
              )}

              {canManage ? (
                <>
                  <div>
                    <label className={label} htmlFor="assignee">Assigned employee</label>
                    <select
                      id="assignee" className={input} disabled={busy} value={ticket.assignee?.id ?? ''}
                      onChange={(e) => run(() => api.assign(ticketId, e.target.value ? Number(e.target.value) : null, user.id))}
                    >
                      <option value="">Unassigned</option>
                      {assignable.map((u) => {
                        const row = workload?.employees.find((e) => e.user_id === u.id)
                        const hint = row ? ` · ${row.open} open${u.id === workload?.least_loaded_user_id ? ' · most capacity' : ''}` : ''
                        return <option key={u.id} value={u.id}>{u.name}{hint}</option>
                      })}
                    </select>
                  </div>

                  <div className="rounded-md border border-slate-200 p-3">
                    <p className={label}>Override priority</p>
                    <div className="mt-1 flex gap-2">
                      <select className={input + ' !mt-0 w-36'} value={newPriority} onChange={(e) => setNewPriority(e.target.value as Priority)}>
                        {PRIORITIES.map((p) => <option key={p}>{p}</option>)}
                      </select>
                      <input
                        className={input + ' !mt-0'} placeholder="Reason for the override (required)"
                        value={priorityReason} onChange={(e) => setPriorityReason(e.target.value)} maxLength={1000}
                      />
                    </div>
                    <div className="mt-2 flex flex-wrap gap-2">
                      <button
                        className={primary}
                        disabled={busy || newPriority === ticket.priority || priorityReason.trim().length < 5}
                        onClick={() => overridePriority(newPriority, priorityReason)}
                      >
                        Apply override
                      </button>
                      {ticket.priority_overridden && (
                        <button
                          className={secondary} disabled={busy}
                          onClick={() => overridePriority(ticket.system_priority, 'Reverted to the system recommendation')}
                        >
                          Revert to {ticket.system_priority}
                        </button>
                      )}
                    </div>
                  </div>
                </>
              ) : (
                <p className="text-xs text-slate-500">Re-assigning and priority overrides are available to managers.</p>
              )}
            </section>

            {/* Audit events, oldest first, with the time elapsed since the previous event. */}
            <section className="border-t border-slate-200 pt-5">
              <h3 className="mb-3 flex items-center gap-1.5 text-sm font-semibold text-slate-900">
                <History size={15} /> Activity timeline <span className="font-normal text-slate-500">({ticket.events.length} events)</span>
              </h3>
              <ol className="space-y-4">
                {ticket.events.map((e, i) => {
                  const { icon: Icon, tone } = eventIcon(e)
                  const prev = i > 0 ? ticket.events[i - 1] : null
                  return (
                    <li key={e.id} className="relative flex gap-3 text-sm">
                      {i < ticket.events.length - 1 && <span className="absolute left-3 top-7 -bottom-4 w-px bg-slate-200" aria-hidden />}
                      <span className={`z-[1] flex h-6 w-6 shrink-0 items-center justify-center rounded-full ${tone}`}><Icon size={14} /></span>
                      <div className="min-w-0 flex-1">
                        <p className="text-slate-800">{describeEvent(e)}</p>
                        {e.note && e.field !== 'created' && <p className="text-xs text-slate-600">“{e.note}”</p>}
                        <p className="text-xs text-slate-500">
                          {formatDate(e.created_at)} · {e.actor?.name ?? 'System'}
                          {prev && <span className="ml-1 text-slate-400">· +{formatElapsed(hoursBetween(prev.created_at, e.created_at))} after previous</span>}
                        </p>
                      </div>
                    </li>
                  )
                })}
              </ol>
            </section>
          </div>
        )}
      </aside>
    </div>
  )
}
