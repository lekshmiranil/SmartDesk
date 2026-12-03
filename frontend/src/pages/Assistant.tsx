import { useEffect, useRef, useState } from 'react'
import type { FormEvent } from 'react'
import { Bot, Send, User as UserIcon } from 'lucide-react'
import { api } from '../api/client'
import { CompactTicketList } from '../components/CompactTicketList'
import type { ChatResponse } from '../types'

interface Message {
  from: 'user' | 'assistant'
  text: string
  response?: ChatResponse
}

// Example prompts the employee can click. These are only suggestions: answers always come from the API.
const EXAMPLES = [
  'Which requests are urgent right now?',
  'Show me all unresolved complaints',
  'How many critical requests are pending?',
  'Which requests have been waiting the longest?',
  'Show requests currently in progress',
  'Which customer issues require immediate attention?',
  'Show me high-priority payment complaints',
]

export function Assistant({ onOpen }: { onOpen: (id: number) => void }) {
  const [messages, setMessages] = useState<Message[]>([
    { from: 'assistant', text: 'Hi, I\'m SmartDesk Assistant. Ask me about urgent, unresolved or long-waiting requests in plain English. I answer from live ticket data.' },
  ])
  const [input, setInput] = useState('')
  const [busy, setBusy] = useState(false)
  const endRef = useRef<HTMLDivElement>(null)

  useEffect(() => { endRef.current?.scrollIntoView({ block: 'end' }) }, [messages, busy])

  const ask = async (text: string) => {
    const q = text.trim()
    if (!q || busy) return
    setMessages((m) => [...m, { from: 'user', text: q }])
    setInput('')
    setBusy(true)
    try {
      const response = await api.chat(q)
      setMessages((m) => [...m, { from: 'assistant', text: response.answer, response }])
    } catch (e) {
      setMessages((m) => [...m, { from: 'assistant', text: `Sorry, I couldn't reach the server: ${(e as Error).message}` }])
    } finally {
      setBusy(false)
    }
  }

  const submit = (e: FormEvent) => { e.preventDefault(); void ask(input) }

  return (
    <div className="flex h-[calc(100vh-9rem)] min-h-96 flex-col rounded-lg border border-slate-200 bg-white shadow-sm">
      <div className="flex-1 space-y-4 overflow-y-auto p-4" aria-live="polite">
        {messages.map((m, i) => (
          <div key={i} className={`flex gap-3 ${m.from === 'user' ? 'justify-end' : ''}`}>
            {m.from === 'assistant' && <span className="mt-0.5 h-7 w-7 shrink-0 rounded-full bg-navy-900 p-1.5 text-white"><Bot size={16} /></span>}
            <div className={`max-w-2xl ${m.from === 'user' ? 'rounded-lg bg-navy-800 px-3 py-2 text-sm text-white' : 'w-full'}`}>
              {m.from === 'user' ? m.text : (
                <div className="rounded-lg border border-slate-200 bg-slate-50">
                  <p className="px-4 py-3 text-sm text-slate-800">{m.text}</p>
                  {m.response && m.response.filters.length > 0 && (
                    <div className="flex flex-wrap items-center gap-1.5 px-4 pb-3 text-xs text-slate-500">
                      Understood as:
                      {m.response.filters.map((f) => <span key={f} className="rounded bg-white px-2 py-0.5 ring-1 ring-inset ring-slate-300">{f}</span>)}
                    </div>
                  )}
                  {m.response && m.response.tickets.length > 0 && (
                    <div className="border-t border-slate-200 bg-white"><CompactTicketList tickets={m.response.tickets} onOpen={onOpen} /></div>
                  )}
                  {m.response && !m.response.understood && (
                    <div className="flex flex-wrap gap-2 px-4 pb-3">
                      {m.response.suggestions.map((s) => (
                        <button key={s} onClick={() => void ask(s)} className="rounded-full border border-slate-300 bg-white px-3 py-1 text-xs text-slate-700 hover:bg-slate-100">{s}</button>
                      ))}
                    </div>
                  )}
                </div>
              )}
            </div>
            {m.from === 'user' && <span className="mt-0.5 h-7 w-7 shrink-0 rounded-full bg-slate-200 p-1.5 text-slate-600"><UserIcon size={16} /></span>}
          </div>
        ))}
        {busy && <p className="pl-10 text-sm text-slate-500">Looking that up…</p>}
        <div ref={endRef} />
      </div>

      <div className="border-t border-slate-200 p-3">
        <div className="mb-2 flex flex-wrap gap-2">
          {EXAMPLES.map((e) => (
            <button key={e} onClick={() => void ask(e)} disabled={busy} className="rounded-full border border-slate-300 bg-white px-3 py-1 text-xs text-slate-600 hover:bg-slate-100 disabled:opacity-50">{e}</button>
          ))}
        </div>
        <form onSubmit={submit} className="flex gap-2">
          <input
            value={input} onChange={(e) => setInput(e.target.value)} maxLength={500} aria-label="Ask a question"
            placeholder="Ask a question, e.g. “How many critical requests are pending?”"
            className="flex-1 rounded-md border border-slate-300 px-3 py-2 text-sm focus:border-navy-600 focus:outline-none focus:ring-1 focus:ring-navy-600"
          />
          <button disabled={busy || !input.trim()} className="inline-flex items-center gap-1.5 rounded-md bg-navy-800 px-4 py-2 text-sm font-medium text-white hover:bg-navy-900 disabled:opacity-50">
            <Send size={15} /> Send
          </button>
        </form>
      </div>
    </div>
  )
}
