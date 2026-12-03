import { useState } from 'react'
import type { FormEvent } from 'react'
import { AlertTriangle, X } from 'lucide-react'
import { api } from '../api/client'
import type { NewTicket } from '../types'

const label = 'block text-xs font-semibold uppercase tracking-wide text-slate-500'
const input =
  'mt-1 w-full rounded-md border border-slate-300 bg-white px-3 py-2 text-sm focus:border-navy-600 focus:outline-none focus:ring-1 focus:ring-navy-600'

export function NewTicketModal({
  categories, onClose, onCreated,
}: {
  categories: string[]
  onClose: () => void
  onCreated: (id: number) => void
}) {
  const [form, setForm] = useState<NewTicket>({
    customer_name: '', customer_email: '', subject: '', description: '', category: categories[0] ?? 'General Enquiry',
  })
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)
  const set = (k: keyof NewTicket, v: string) => setForm((f) => ({ ...f, [k]: v }))

  const submit = async (e: FormEvent) => {
    e.preventDefault()
    setBusy(true)
    setError(null)
    try {
      const t = await api.createTicket(form) // priority is computed server-side by the engine
      onCreated(t.id)
    } catch (err) {
      setError((err as Error).message)
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center p-4">
      <div className="absolute inset-0 bg-slate-900/40" onClick={onClose} aria-hidden />
      <form onSubmit={submit} className="relative max-h-full w-full max-w-lg overflow-y-auto rounded-lg bg-white p-6 shadow-xl" aria-label="New ticket">
        <div className="mb-4 flex items-center justify-between">
          <h2 className="text-lg font-semibold text-slate-900">New customer request</h2>
          <button type="button" onClick={onClose} className="rounded p-1 text-slate-500 hover:bg-slate-100" aria-label="Close"><X size={18} /></button>
        </div>
        <p className="mb-4 text-sm text-slate-500">Priority is recommended automatically from the content; you can override it afterwards.</p>

        {error && (
          <div role="alert" className="mb-4 flex gap-2 rounded-md border border-red-200 bg-red-50 p-3 text-sm text-red-700">
            <AlertTriangle size={16} className="mt-0.5 shrink-0" /> <span>{error}</span>
          </div>
        )}

        <div className="grid gap-4 sm:grid-cols-2">
          <div>
            <label className={label} htmlFor="nt-name">Customer name</label>
            <input id="nt-name" required minLength={2} className={input} value={form.customer_name} onChange={(e) => set('customer_name', e.target.value)} />
          </div>
          <div>
            <label className={label} htmlFor="nt-email">Customer email</label>
            <input id="nt-email" required type="email" className={input} value={form.customer_email} onChange={(e) => set('customer_email', e.target.value)} />
          </div>
          <div className="sm:col-span-2">
            <label className={label} htmlFor="nt-subject">Subject</label>
            <input id="nt-subject" required minLength={3} maxLength={200} className={input} value={form.subject} onChange={(e) => set('subject', e.target.value)} />
          </div>
          <div className="sm:col-span-2">
            <label className={label} htmlFor="nt-category">Category</label>
            <select id="nt-category" className={input} value={form.category} onChange={(e) => set('category', e.target.value)}>
              {categories.map((c) => <option key={c}>{c}</option>)}
            </select>
          </div>
          <div className="sm:col-span-2">
            <label className={label} htmlFor="nt-desc">Description</label>
            <textarea id="nt-desc" required minLength={10} rows={5} className={input} value={form.description} onChange={(e) => set('description', e.target.value)} />
          </div>
        </div>

        <div className="mt-6 flex justify-end gap-2">
          <button type="button" onClick={onClose} className="rounded-md border border-slate-300 px-4 py-2 text-sm text-slate-700 hover:bg-slate-50">Cancel</button>
          <button disabled={busy} className="rounded-md bg-navy-800 px-4 py-2 text-sm font-medium text-white hover:bg-navy-900 disabled:opacity-50">
            {busy ? 'Creating…' : 'Create request'}
          </button>
        </div>
      </form>
    </div>
  )
}
