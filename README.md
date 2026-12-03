# SmartDesk – Intelligent Customer Support Management

Prioritises customer requests with an **explainable** impact-based engine, tracks unresolved
tickets until an employee closes them, and answers plain-English questions from live data.

| Layer    | Tech                                                    |
|----------|---------------------------------------------------------|
| Frontend | React 19, TypeScript, Tailwind CSS 4, Lucide icons (Vite) |
| Backend  | Python 3.11, FastAPI, Pydantic v2                       |
| Database | SQLite via SQLAlchemy 2 (PostgreSQL-ready)              |

## Run it

Two terminals (Windows paths shown; on macOS/Linux use `source .venv/bin/activate`).

```bash
# 1. Backend  ->  http://127.0.0.1:8000  (interactive docs at /docs)
cd backend
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
uvicorn app.main:app --port 8000        # creates smartdesk.db and seeds demo data on first start

# 2. Frontend ->  http://127.0.0.1:5173
cd frontend
npm install
npm run dev
```

Tests: `cd backend && .venv\Scripts\python -m pytest -q` (uses a temporary DB, never your real one).
To reset the demo data, stop the backend and delete `backend/smartdesk.db`.

Config (environment variables): `SMARTDESK_DATABASE_URL`, `SMARTDESK_ESCALATION_CRITICAL_HOURS` (default 4),
`SMARTDESK_ESCALATION_HIGH_HOURS` (default 0 = off), `SMARTDESK_CORS_ORIGINS`, and the SLA targets below.

### SLA configuration

| Priority | First response | Resolution | Env variables (hours)                                                             |
|----------|----------------|------------|-----------------------------------------------------------------------------------|
| CRITICAL | 0.5 h (30 min) | 4 h        | `SMARTDESK_SLA_CRITICAL_RESPONSE_HOURS`, `SMARTDESK_SLA_CRITICAL_RESOLUTION_HOURS` |
| HIGH     | 2 h            | 24 h       | `SMARTDESK_SLA_HIGH_RESPONSE_HOURS`, `SMARTDESK_SLA_HIGH_RESOLUTION_HOURS`         |
| MEDIUM   | 8 h            | 72 h       | `SMARTDESK_SLA_MEDIUM_RESPONSE_HOURS`, `SMARTDESK_SLA_MEDIUM_RESOLUTION_HOURS`     |
| LOW      | 24 h           | 120 h      | `SMARTDESK_SLA_LOW_RESPONSE_HOURS`, `SMARTDESK_SLA_LOW_RESOLUTION_HOURS`           |

`SMARTDESK_SLA_AT_RISK_FRACTION` (default `0.25`): a running clock is "at risk" when less than this share of
its window remains. Invalid values (non-numeric, zero, negative) stop the app at startup with a clear message.
Example: `set SMARTDESK_SLA_HIGH_RESOLUTION_HOURS=12` then start `uvicorn`.

> **24/7 clock, not business hours.** The prototype measures SLA time in continuous calendar hours. It does
> **not** model working hours, weekends, public holidays or "waiting on customer" pauses. A ticket raised at
> 18:00 Friday keeps counting through the weekend. A production system would add a business-hours calendar
> to `services/sla.py` (the only place that does the arithmetic).

## Architecture

```
React UI --/api (Vite proxy, CORS also enabled)--> FastAPI routers --> services --> SQLAlchemy --> SQLite
```

```
backend/app
  main.py                  wiring only: CORS, routers, error -> HTTP mapping, startup
  config.py  database.py   env-driven settings, engine/session
  models.py  schemas.py    ORM tables  |  Pydantic API contract (validation)
  routers/                 thin HTTP layer (tickets.py, misc.py = dashboard/chat/users/activity)
  services/
    priority.py            explainable priority engine (pure functions, no DB/HTTP)
    ticket_service.py      queries, lifecycle rules, override, assignment, audit events
    sla.py                 SLA deadlines / remaining time / overdue state (pure function + matching SQL)
    workload_service.py    open tickets per employee (one GROUP BY query)
    dashboard_service.py   all statistics = SQL aggregates at request time
    chat/                  base.py (interface) · rules.py (intent parser) · engine.py (runs query, writes answer)
  seed.py                  35 realistic tickets; priorities come from the real engine
frontend/src
  api/client.ts            the only file that calls the backend
  pages/                   Dashboard, Tickets, Assistant, Admin
  components/              Badges, Charts (SVG), TicketDrawer, NewTicketModal, ...
```

### Database
`users` (role: AGENT / MANAGER / ADMIN) · `tickets` (all required fields plus `system_priority`,
`priority_score`, `priority_overridden`, `override_reason`, `resolved_at`) · `ticket_events`
(append-only audit trail of every status / priority / assignee change, with actor and note).
Indexed on status, priority, category, created_at, (status, priority) and (assignee, status).

### API
`GET/POST /api/tickets` · `GET /api/tickets/unresolved` · `GET /api/tickets/{id}` ·
`PATCH /api/tickets/{id}/status|priority|assign` · `GET /api/dashboard/stats` · `GET /api/workload` ·
`POST /api/chat` · `GET /api/users|activity|config|health`. Lists support `q, priority, status, category,
assignee_id, unassigned, unresolved_only, escalated_only, sla (breached|at_risk), sort, order, page, page_size`.

Additive changes for SLA / workload / timeline (no existing field was removed or renamed):
- every ticket object gains an `sla` object (targets, due dates, remaining hours, state, `is_overdue`);
- `GET /api/dashboard/stats` gains `sla_overdue`, `sla_at_risk`, `sla_compliance_pct`;
- `GET /api/tickets` gains the `sla` filter; `GET /api/config` gains `sla_policy`, `sla_at_risk_fraction`, `sla_clock`;
- new `GET /api/workload`;
- `events` in `GET /api/tickets/{id}` are now **oldest first** (was newest first). `GET /api/activity`
  (global audit log) is unchanged and still newest first.

### SLA, workload and timeline: how they work
- **Nothing new is stored.** There are no new tables or columns, so existing databases keep working unchanged.
  SLA state is derived at read time from `created_at`, `resolved_at`, the ticket's *current* priority and the
  audit events.
- **First response** = the first time a ticket left PENDING (earliest `status → IN_PROGRESS` event).
  **Response due** = created + response target; **resolution due** = created + resolution target.
- **States per clock:** `MET`, `ON_TRACK`, `AT_RISK`, `BREACHED`. A ticket's overall state looks at the clocks still
  running (what needs action now). A late first response stays visible on the ticket and counts against
  compliance. **Compliance** = % of resolved tickets that met *both* targets.
- Because targets follow the current priority, a manual priority override immediately changes the deadlines.
- The SQL used for dashboard counts and list filters mirrors the Python calculation, and tests assert they agree.
- **Workload:** open (pending + in progress) tickets per employee, priority mix, SLA-overdue and oldest-open age.
  "High load" = at least 1.5× the agents' average. "Most capacity" is only a suggestion; assignment stays manual.
- **Timeline:** the ticket drawer lists audit events oldest → newest, with an icon per event type and the time
  elapsed since the previous event. Tickets created *before* this feature may lack an assignment event.
Errors: 404 not found, 409 business-rule violation (e.g. illegal status jump, resolving without
notes), 422 validation.

## Interview answers

1. **How does it help employees decide?** Work is ranked by impact, every ranking comes with a
   reason, urgent items are visually loud, and the assistant answers "what should I do next?".
2. **How are requests prioritised?** `services/priority.py` scores four dimensions (security,
   financial, service disruption, customer impact) from 0–100. Signals include category baseline,
   parsed money amounts, outage *scope* (one customer vs. everyone), refund delay in days, with
   simple negation handling ("this is not fraud"). Score = strongest dimension + 25 % of the
   second; ≥80 CRITICAL, ≥55 HIGH, ≥30 MEDIUM, else LOW.
3. **How do urgent requests stand out?** Critical rows get a red edge and tint, a solid red
   badge, sort first, have their own dashboard panel, and show an *Escalated* badge once open
   past the threshold.
4. **How are unresolved requests tracked?** Lifecycle PENDING → IN PROGRESS → RESOLVED.
   Resolving needs an employee action *and* notes; nothing auto-resolves. "Open for" is derived
   from timestamps at read time; each change is logged in `ticket_events`.
5. **Who uses it?** Agents: their queue + status updates. Managers: dashboard, all tickets,
   re-assign, override priority. Admins: all of that plus users and the audit log.
   *Prototype caveat: roles are a demo switcher; the backend records the actor but does not yet
   enforce permissions.*
6. **How can employees trust it?** Every priority shows its reason, score and the original
   system recommendation; overrides require a written reason, are flagged, are audit-logged and
   can be reverted. The chat shows how it interpreted a question ("Understood as…") and says so
   when it cannot understand.
7. **Scaling to thousands per day?** Change one URL for PostgreSQL; indexes and server-side
   pagination exist; services are HTTP-free so escalation/notification jobs can run in a worker
   (Celery/APScheduler) on a schedule; the API is stateless so multiple instances can run behind
   a load balancer; the chat classifier is an interface that an LLM can implement. Next steps:
   Alembic migrations, JWT auth + RBAC enforcement, cursor pagination, caching of dashboard stats.

## Known limitations
- SLA uses a 24/7 clock (no business hours, holidays or customer-wait pauses). SLA compliance is recomputed
  from all resolved tickets on each dashboard load, which is fine for a prototype; at scale, store the first-response
  time on the ticket and pre-aggregate.
- No authentication; actor and role come from the header switcher.
- Priority engine is English-only and regex-based; negation handling is shallow. It is a
  recommendation that employees can override, and `classify()` is the seam for an ML/LLM model.
- Schema is created with `create_all` (no migrations); escalation is computed at read time
  (no background job or notifications yet).
