import { useCallback, useEffect, useMemo, useState } from 'react'
import { Bot, LayoutDashboard, Menu, ShieldCheck, Ticket as TicketIcon, Users, X } from 'lucide-react'
import type { LucideIcon } from 'lucide-react'
import { api } from './api/client'
import { NewTicketModal } from './components/NewTicketModal'
import { TicketDrawer } from './components/TicketDrawer'
import { UserContext } from './context/UserContext'
import { roleLabel } from './lib/format'
import { Admin } from './pages/Admin'
import { Assistant } from './pages/Assistant'
import { Dashboard } from './pages/Dashboard'
import { Tickets } from './pages/Tickets'
import { Workload } from './pages/Workload'
import type { AppConfig, Role, User } from './types'

type Page = 'dashboard' | 'tickets' | 'workload' | 'assistant' | 'admin'

interface NavItem { page: Page; label: string; icon: LucideIcon }

// What each role needs: agents work their queue; managers monitor everything; admins also see system activity.
const NAV: Record<Role, NavItem[]> = {
  AGENT: [
    { page: 'tickets', label: 'My Tickets', icon: TicketIcon },
    { page: 'assistant', label: 'Assistant', icon: Bot },
  ],
  MANAGER: [
    { page: 'dashboard', label: 'Dashboard', icon: LayoutDashboard },
    { page: 'tickets', label: 'Customer Requests', icon: TicketIcon },
    { page: 'workload', label: 'Team Workload', icon: Users },
    { page: 'assistant', label: 'Assistant', icon: Bot },
  ],
  ADMIN: [
    { page: 'dashboard', label: 'Dashboard', icon: LayoutDashboard },
    { page: 'tickets', label: 'Customer Requests', icon: TicketIcon },
    { page: 'workload', label: 'Team Workload', icon: Users },
    { page: 'assistant', label: 'Assistant', icon: Bot },
    { page: 'admin', label: 'Administration', icon: ShieldCheck },
  ],
}

const TITLES: Record<Page, string> = {
  dashboard: 'Dashboard',
  tickets: 'Customer Requests',
  workload: 'Team Workload',
  assistant: 'SmartDesk Assistant',
  admin: 'Administration',
}

const PAGES: Page[] = ['dashboard', 'tickets', 'workload', 'assistant', 'admin']

function parseHash(): { page: Page | null; ticket: number | null } {
  const [p, id] = location.hash.slice(1).split('/')
  return { page: PAGES.includes(p as Page) ? (p as Page) : null, ticket: Number(id) || null }
}

export default function App() {
  const [users, setUsers] = useState<User[]>([])
  const [config, setConfig] = useState<AppConfig | null>(null)
  const [loadError, setLoadError] = useState<string | null>(null)
  const [userId, setUserId] = useState<number | null>(() => Number(localStorage.getItem('smartdesk.userId')) || null)
  const [page, setPage] = useState<Page | null>(() => parseHash().page)
  const [openTicket, setOpenTicket] = useState<number | null>(() => parseHash().ticket)
  const [creating, setCreating] = useState(false)
  const [ticketsAssignee, setTicketsAssignee] = useState<string | undefined>(undefined) // set by Team Workload deep links
  const [version, setVersion] = useState(0) // bumped after any change so lists/dashboards refetch
  const [menuOpen, setMenuOpen] = useState(false)

  useEffect(() => {
    Promise.all([api.users(), api.config()])
      .then(([u, c]) => { setUsers(u); setConfig(c); setLoadError(null) })
      .catch((e: Error) => setLoadError(e.message))
  }, [])

  // Default to the first manager so the demo opens on the full dashboard.
  const user = useMemo(
    () => users.find((u) => u.id === userId) ?? users.find((u) => u.role === 'MANAGER') ?? users[0] ?? null,
    [users, userId],
  )
  const nav = user ? NAV[user.role] : []
  const activePage: Page | null = page && nav.some((n) => n.page === page) ? page : nav[0]?.page ?? null

  // Keep the URL hash in sync (#tickets, #tickets/14) so views are linkable / shareable.
  useEffect(() => {
    if (activePage) history.replaceState(null, '', `#${activePage}${openTicket ? `/${openTicket}` : ''}`)
  }, [activePage, openTicket])

  const changed = useCallback(() => setVersion((v) => v + 1), [])
  const closeTicket = useCallback(() => setOpenTicket(null), [])

  if (loadError) {
    return (
      <div className="flex h-full items-center justify-center p-6">
        <div role="alert" className="max-w-md rounded-lg border border-red-200 bg-white p-6 text-center shadow-sm">
          <p className="font-semibold text-red-700">Could not load SmartDesk</p>
          <p className="mt-2 text-sm text-slate-600">{loadError}</p>
          <p className="mt-2 text-xs text-slate-500">Start the API: <code>uvicorn app.main:app --port 8000</code> in <code>backend/</code></p>
          <button onClick={() => location.reload()} className="mt-4 rounded-md bg-navy-800 px-4 py-2 text-sm font-medium text-white">Retry</button>
        </div>
      </div>
    )
  }
  if (!user || !config || !activePage) return <div className="p-6 text-sm text-slate-500">Loading…</div>

  return (
    <UserContext.Provider value={{ user, users }}>
      <div className="flex h-full">
        {menuOpen && <div className="fixed inset-0 z-20 bg-slate-900/40 lg:hidden" onClick={() => setMenuOpen(false)} aria-hidden />}
        <aside className={`fixed inset-y-0 left-0 z-30 flex w-60 flex-col bg-navy-900 text-white transition-transform lg:static lg:translate-x-0 ${menuOpen ? 'translate-x-0' : '-translate-x-full'}`}>
          <div className="flex h-16 items-center justify-between px-5">
            <span className="text-lg font-semibold tracking-tight">SmartDesk</span>
            <button className="lg:hidden" onClick={() => setMenuOpen(false)} aria-label="Close menu"><X size={18} /></button>
          </div>
          <nav className="flex-1 space-y-1 px-3 py-2" aria-label="Main">
            {nav.map(({ page: p, label, icon: Icon }) => (
              <button
                key={p} onClick={() => { setPage(p); setMenuOpen(false); if (p === 'tickets') setTicketsAssignee(undefined) }}
                aria-current={activePage === p ? 'page' : undefined}
                className={`flex w-full items-center gap-3 rounded-md px-3 py-2 text-sm font-medium ${activePage === p ? 'bg-navy-700 text-white' : 'text-navy-100 hover:bg-navy-800'}`}
              >
                <Icon size={17} /> {label}
              </button>
            ))}
          </nav>
          <p className="px-5 py-4 text-xs text-navy-200">Customer Support Management</p>
        </aside>

        <div className="flex min-w-0 flex-1 flex-col">
          <header className="flex h-16 shrink-0 items-center justify-between gap-4 border-b border-slate-200 bg-white px-4 sm:px-6">
            <div className="flex items-center gap-3">
              <button className="lg:hidden" onClick={() => setMenuOpen(true)} aria-label="Open menu"><Menu size={20} /></button>
              <h1 className="text-lg font-semibold text-slate-900">{TITLES[activePage]}</h1>
            </div>
            <label className="flex items-center gap-2 text-sm text-slate-600">
              <span className="hidden sm:inline">Acting as</span>
              <select
                value={user.id}
                onChange={(e) => { setUserId(Number(e.target.value)); localStorage.setItem('smartdesk.userId', e.target.value); setPage(null) }}
                className="rounded-md border border-slate-300 bg-white px-2 py-1.5 text-sm"
                aria-label="Switch user (demo)"
              >
                {users.map((u) => <option key={u.id} value={u.id}>{u.name} · {roleLabel(u.role)}</option>)}
              </select>
            </label>
          </header>

          <main className="flex-1 overflow-y-auto p-4 sm:p-6">
            {activePage === 'dashboard' && <Dashboard onOpen={setOpenTicket} version={version} />}
            {activePage === 'tickets' && (
              <Tickets
                key={`${user.id}-${ticketsAssignee ?? ''}`} initialAssignee={ticketsAssignee}
                onOpen={setOpenTicket} onNew={() => setCreating(true)} categories={config.categories} version={version}
              />
            )}
            {activePage === 'workload' && (
              <Workload version={version} onViewTickets={(a) => { setTicketsAssignee(a); setPage('tickets') }} />
            )}
            {activePage === 'assistant' && <Assistant onOpen={setOpenTicket} />}
            {activePage === 'admin' && <Admin version={version} onOpen={setOpenTicket} />}
          </main>
        </div>
      </div>

      {openTicket !== null && <TicketDrawer ticketId={openTicket} onClose={closeTicket} onChanged={changed} />}
      {creating && (
        <NewTicketModal
          categories={config.categories}
          onClose={() => setCreating(false)}
          onCreated={(id) => { setCreating(false); changed(); setOpenTicket(id) }}
        />
      )}
    </UserContext.Provider>
  )
}
