import { useEffect, useState } from 'react'
import { api } from '../api/client'
import { useCurrentUser } from '../context/UserContext'
import { formatDate, roleLabel, statusLabel } from '../lib/format'
import type { AppConfig, TicketEvent } from '../types'

const card = 'rounded-lg border border-slate-200 bg-white shadow-sm'

function describe(e: TicketEvent): string {
  const f = (v: string | null) => (v ? statusLabel(v) : 'none')
  switch (e.field) {
    case 'created': return `created (${e.new_value})`
    case 'status': return `status ${f(e.old_value)} → ${f(e.new_value)}`
    case 'priority': return `priority ${e.old_value} → ${e.new_value}`
    case 'assignee': return `assigned ${e.old_value ?? 'nobody'} → ${e.new_value ?? 'nobody'}`
  }
}

export function Admin({ version, onOpen }: { version: number; onOpen: (id: number) => void }) {
  const { users } = useCurrentUser()
  const [events, setEvents] = useState<TicketEvent[]>([])
  const [config, setConfig] = useState<AppConfig | null>(null)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    api.activity(40).then(setEvents).catch((e: Error) => setError(e.message))
    api.config().then(setConfig).catch(() => undefined)
  }, [version])

  return (
    <div className="grid gap-6 lg:grid-cols-2">
      <section className={`${card} overflow-hidden`}>
        <h2 className="border-b border-slate-200 px-4 py-3 text-sm font-semibold text-slate-900">Users &amp; roles</h2>
        <table className="min-w-full divide-y divide-slate-100 text-sm">
          <thead className="bg-slate-50 text-left text-xs uppercase tracking-wide text-slate-500">
            <tr><th className="px-4 py-2">Name</th><th className="px-4 py-2">Email</th><th className="px-4 py-2">Role</th></tr>
          </thead>
          <tbody className="divide-y divide-slate-100">
            {users.map((u) => (
              <tr key={u.id}>
                <td className="px-4 py-2.5 font-medium text-slate-900">{u.name}</td>
                <td className="px-4 py-2.5 text-slate-600">{u.email}</td>
                <td className="px-4 py-2.5"><span className="rounded bg-navy-50 px-2 py-0.5 text-xs font-medium text-navy-700">{roleLabel(u.role)}</span></td>
              </tr>
            ))}
          </tbody>
        </table>
        {config && (
          <p className="border-t border-slate-200 px-4 py-3 text-xs text-slate-500">
            System setting: critical requests escalate after <strong>{config.escalation_critical_hours}h</strong> unresolved
            (set with the <code>SMARTDESK_ESCALATION_CRITICAL_HOURS</code> environment variable).
          </p>
        )}
      </section>

      <section className={`${card} overflow-hidden`}>
        <h2 className="border-b border-slate-200 px-4 py-3 text-sm font-semibold text-slate-900">System activity (audit log)</h2>
        {error && <p role="alert" className="p-4 text-sm text-red-700">{error}</p>}
        <ul className="max-h-[32rem] divide-y divide-slate-100 overflow-y-auto">
          {events.map((e) => (
            <li key={e.id} className="px-4 py-2.5 text-sm">
              <button className="font-mono text-xs text-navy-700 hover:underline" onClick={() => onOpen(e.ticket_id)}>{e.ticket_number}</button>{' '}
              <span className="text-slate-800">{describe(e)}</span>
              <p className="text-xs text-slate-500">{formatDate(e.created_at)} · {e.actor?.name ?? 'System'}</p>
            </li>
          ))}
        </ul>
      </section>
    </div>
  )
}
