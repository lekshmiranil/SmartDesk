# SmartDesk – Intelligent Customer Support Management

SmartDesk is a customer support management application designed to help employees organize customer requests, identify urgent issues, monitor service deadlines, and track unresolved tickets.

It uses an explainable, impact-based priority engine and provides a rule-based assistant that answers natural-language questions using live ticket data.

## Key Features

- **Dashboard:** Displays ticket statistics, priority distribution, and SLA performance.
- **Ticket Management:** Create, search, filter, assign, and update customer support tickets.
- **Priority Classification:** Automatically classifies tickets based on customer impact and other factors, with explanations for the assigned priority.
- **SLA Monitoring:** Tracks first-response and resolution deadlines based on ticket priority.
- **Escalation:** Flags critical tickets that stay unresolved beyond a configurable threshold.
- **User Roles (prototype):** Support Agent, Support Manager and Administrator views, selected with a demo switcher.
- **Team Workload:** Provides an overview of employee workloads and unassigned requests.
- **Activity Timeline:** Maintains a history of ticket status, priority, and assignment changes.
- **Support Assistant:** Uses intent detection and structured database queries to answer questions about ticket information.

## Technology Stack

| Layer | Technologies |
|---|---|
| Frontend | React 19, TypeScript, Tailwind CSS 4, Lucide React, Vite |
| Backend | Python 3.11, FastAPI, Pydantic v2 |
| Database | SQLite with SQLAlchemy 2 |
| Communication | REST APIs |

## System Architecture

The application follows a frontend-backend-database architecture.

React communicates with the FastAPI backend through REST APIs. The backend handles request validation and business logic, while SQLAlchemy manages database operations with SQLite.

```text
React Frontend
      |
      | HTTP / REST API
      v
FastAPI Backend
      |
      v
Business Logic and Services
      |
      v
SQLAlchemy ORM
      |
      v
SQLite Database
```

## How It Works

### Ticket Priority Classification

The priority engine evaluates customer requests using impact-related dimensions such as security, financial impact, service disruption, and customer impact.

It calculates a priority score and assigns one of four levels:

- Critical
- High
- Medium
- Low

The system also provides an explanation for its recommendation. Employees can manually override a priority by providing a reason, while the original system recommendation remains available.

### SLA Monitoring

SmartDesk monitors two service deadlines:

- **First-response deadline:** The expected time within which an employee should begin handling a ticket.
- **Resolution deadline:** The expected time within which the ticket should be resolved.

SLA targets vary according to ticket priority. The defaults are:

| Priority | First Response | Resolution |
|---|---:|---:|
| Critical | 30 minutes | 4 hours |
| High | 2 hours | 24 hours |
| Medium | 8 hours | 72 hours |
| Low | 24 hours | 120 hours |

The backend calculates SLA status and identifies tickets as On Track, At Risk, Breached, or Met. "First response" means the first time a ticket moves out of Pending. Deadlines follow the ticket's current priority, so a manual priority override changes them immediately.

**Configuring the targets.** Each target is set with an environment variable, in hours, read when the backend starts:

| Priority | First response | Resolution |
|---|---|---|
| Critical | `SMARTDESK_SLA_CRITICAL_RESPONSE_HOURS` | `SMARTDESK_SLA_CRITICAL_RESOLUTION_HOURS` |
| High | `SMARTDESK_SLA_HIGH_RESPONSE_HOURS` | `SMARTDESK_SLA_HIGH_RESOLUTION_HOURS` |
| Medium | `SMARTDESK_SLA_MEDIUM_RESPONSE_HOURS` | `SMARTDESK_SLA_MEDIUM_RESOLUTION_HOURS` |
| Low | `SMARTDESK_SLA_LOW_RESPONSE_HOURS` | `SMARTDESK_SLA_LOW_RESOLUTION_HOURS` |

`SMARTDESK_SLA_AT_RISK_FRACTION` (default `0.25`) sets when a running clock counts as "At Risk": when less than that share of its window remains. Invalid values (non-numeric, zero or negative) stop the backend at startup with an error message. Example (Windows): `set SMARTDESK_SLA_HIGH_RESOLUTION_HOURS=12`, then start `uvicorn`.

> **24/7 clock, not business hours.** The prototype measures SLA time in continuous calendar hours. It does **not** model working hours, weekends, public holidays or "waiting on customer" pauses, so a ticket raised late on Friday keeps counting through the weekend.

### Escalation

A Critical ticket that is still unresolved after a configurable threshold (default 4 hours, set with `SMARTDESK_ESCALATION_CRITICAL_HOURS`) shows an "Escalated" indicator and is counted on the dashboard. Nothing is ever resolved automatically: only an employee action, with resolution notes, moves a ticket to Resolved.

### User Roles

| Role | Typical use |
|---|---|
| Support Agent | Works their own queue and updates ticket status |
| Support Manager | Monitors all requests, SLA and workload; reassigns tickets and overrides priorities |
| Administrator | Everything above, plus users and the system activity log |

In this prototype the role is chosen with the "Acting as" dropdown in the header. There is no login, and the backend does **not** enforce permissions; it only records who made each change in the audit history.

### Team Workload

The workload module provides information about open tickets assigned to employees, including priority distribution and SLA status. It also helps identify unassigned requests and employees with comparatively high workloads.

### Activity Timeline

Ticket-related changes are recorded in an activity history, including status updates, priority changes, and assignment changes. This provides visibility into how a ticket has progressed.

### Support Assistant

The assistant uses intent detection to interpret supported questions and retrieve relevant information from the database through structured queries.

It does not currently depend on an external LLM API.

## Database Design

The application uses SQLite with SQLAlchemy as its Object-Relational Mapping (ORM) tool.

The main database tables are:

- `users` – Stores employee information and roles.
- `tickets` – Stores customer requests, priorities, statuses, assignments, and related information.
- `ticket_events` – Maintains an audit history of ticket changes.

SLA information is calculated when requested rather than stored as additional ticket columns.

## Project Structure

```text
smartdesk/
├── backend/
│   ├── app/
│   │   ├── main.py
│   │   ├── config.py
│   │   ├── database.py
│   │   ├── models.py
│   │   ├── schemas.py
│   │   ├── seed.py
│   │   ├── routers/
│   │   └── services/
│   │       ├── priority.py
│   │       ├── ticket_service.py
│   │       ├── sla.py
│   │       ├── workload_service.py
│   │       ├── dashboard_service.py
│   │       └── chat/
│   ├── tests/
│   └── requirements.txt
├── frontend/
│   └── src/
│       ├── api/
│       ├── pages/
│       └── components/
└── README.md
```

## Installation and Setup

### Prerequisites

- Python 3.11
- Node.js 20.19+ or 22.12+ (required by Vite) and npm

### 1. Start the Backend

Open a terminal:

```bash
cd backend
python -m venv .venv
.venv\Scripts\activate          # Windows
# source .venv/bin/activate     # macOS / Linux
pip install -r requirements.txt
uvicorn app.main:app --port 8000
```

Backend: `http://127.0.0.1:8000`

Interactive API documentation: `http://127.0.0.1:8000/docs`

### 2. Start the Frontend

Open another terminal:

```bash
cd frontend
npm install
npm run dev
```

Frontend: `http://localhost:5173`

The frontend proxies `/api` requests to the backend on port 8000, so start the backend first.

The database (`backend/smartdesk.db`) and demo data are created on the first backend startup. To reset the demo data, stop the backend and delete `backend/smartdesk.db`; it is recreated on the next start.

### Main API Endpoints

Full interactive documentation is at `/docs`.

| Endpoint | Purpose |
|---|---|
| `GET /api/tickets`, `POST /api/tickets` | List (search, filter, sort, paginate) and create tickets |
| `GET /api/tickets/unresolved` | Tickets not yet resolved |
| `GET /api/tickets/{id}` | Ticket details with SLA and activity timeline |
| `PATCH /api/tickets/{id}/status`, `/priority`, `/assign` | Update status, override priority, assign an employee |
| `GET /api/dashboard/stats` | Dashboard statistics, including SLA figures |
| `GET /api/workload` | Open tickets per employee |
| `POST /api/chat` | Support Assistant |
| `GET /api/users`, `/api/activity`, `/api/config`, `/api/health` | Users, audit log, UI configuration, health check |

### Running Tests

From the backend directory:

```bash
.venv\Scripts\python -m pytest -q          # Windows
# .venv/bin/python -m pytest -q            # macOS / Linux
```

The tests use a temporary database, never `smartdesk.db`.

## Development Reflection

Developing SmartDesk helped me understand how different components of a full-stack application work together to solve a practical business problem.

I explored how a React frontend communicates with a Python backend through REST APIs, and how SQLAlchemy simplifies database operations. Working on the priority classification and SLA modules also helped me understand how business rules can be translated into backend logic.

One of the important things I learned was that managing customer requests involves more than simply storing complaints. It also requires tracking responsibility, identifying urgency, monitoring deadlines, and maintaining a history of changes.

I focused on making the application's decisions understandable, especially when assigning ticket priorities and monitoring SLA status.

## Limitations and Future Improvements

SmartDesk is currently a prototype. Some areas that could be improved include:

- Implementing authentication and role-based access control.
- Integrating PostgreSQL for a more production-oriented database setup.
- Supporting business-hour-based SLA calculations and holiday schedules.
- Adding email notifications and background escalation tasks.
- Improving priority classification using machine learning or an LLM.
- Introducing database migrations and additional performance optimizations.
- Expanding the assistant to support more flexible natural-language questions.

