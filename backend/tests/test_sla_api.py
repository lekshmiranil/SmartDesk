"""SLA through the API + consistency between the SQL counts and the per-ticket calculation."""
from tests.test_api import make_ticket

CRITICAL = dict(
    subject="Unauthorized transactions on my account",
    description="I see transactions of $15,000 that I did not make, this is fraud and the money was stolen.",
    category="Fraud",
)


def test_new_ticket_has_running_response_clock(client):
    t = make_ticket(client, **CRITICAL)
    sla = t["sla"]
    assert t["priority"] == "CRITICAL"
    assert sla["response_target_hours"] == 0.5 and sla["resolution_target_hours"] == 4.0
    assert sla["first_response_at"] is None and sla["active_clock"] == "RESPONSE"
    assert sla["state"] == "ON_TRACK" and not sla["is_overdue"]


def test_start_work_satisfies_response_and_resolve_closes_clock(client):
    tid = make_ticket(client, **CRITICAL)["id"]
    started = client.patch(f"/api/tickets/{tid}/status", json={"status": "IN_PROGRESS", "actor_id": 1}).json()["sla"]
    assert started["first_response_at"] and started["response_state"] == "MET" and started["active_clock"] == "RESOLUTION"
    done = client.patch(f"/api/tickets/{tid}/status", json={"status": "RESOLVED", "resolution_notes": "Card blocked", "actor_id": 1}).json()["sla"]
    assert done["state"] == "MET" and done["active_clock"] is None and done["resolution_remaining_hours"] is None
    reopened = client.patch(f"/api/tickets/{tid}/status", json={"status": "IN_PROGRESS"}).json()["sla"]
    assert reopened["active_clock"] == "RESOLUTION" and reopened["state"] != "MET"


def test_priority_override_changes_sla_targets(client):
    tid = make_ticket(client, subject="Question about hours", description="How do I find the branch opening hours please?",
                      category="General Enquiry")["id"]
    before = client.get(f"/api/tickets/{tid}").json()
    assert before["priority"] == "LOW" and before["sla"]["resolution_target_hours"] == 120.0
    after = client.patch(f"/api/tickets/{tid}/priority", json={"priority": "CRITICAL", "reason": "VIP escalation", "actor_id": 4}).json()
    assert after["sla"]["response_target_hours"] == 0.5 and after["sla"]["resolution_target_hours"] == 4.0


def test_dashboard_sla_counts_match_filters_and_per_ticket_state(client):
    stats = client.get("/api/dashboard/stats").json()
    open_tickets = client.get("/api/tickets/unresolved?page_size=100").json()["items"]
    assert len(open_tickets) == stats["unresolved"]  # the page covers every open ticket

    expected_overdue = sum(t["sla"]["is_overdue"] for t in open_tickets)
    expected_at_risk = sum(t["sla"]["state"] == "AT_RISK" for t in open_tickets)
    assert stats["sla_overdue"] == expected_overdue > 0  # seed data guarantees some overdue tickets
    assert stats["sla_at_risk"] == expected_at_risk

    breached = client.get("/api/tickets?sla=breached&page_size=100").json()
    assert breached["total"] == expected_overdue and all(t["sla"]["is_overdue"] for t in breached["items"])
    at_risk = client.get("/api/tickets?sla=at_risk&page_size=100").json()
    assert at_risk["total"] == expected_at_risk and all(t["sla"]["state"] == "AT_RISK" for t in at_risk["items"])
    assert client.get("/api/tickets?sla=bogus").status_code == 422


def test_resolved_tickets_are_never_overdue_and_compliance_matches(client):
    resolved = client.get("/api/tickets?status=RESOLVED&page_size=100").json()["items"]
    assert resolved and all(t["sla"]["state"] in ("MET", "BREACHED") and not t["sla"]["is_overdue"] for t in resolved)
    met = sum(t["sla"]["state"] == "MET" for t in resolved)
    stats = client.get("/api/dashboard/stats").json()
    assert stats["sla_compliance_pct"] == round(100 * met / len(resolved), 1)


def test_sla_is_in_detail_chat_and_config(client):
    detail = client.get("/api/tickets/1").json()
    assert detail["sla"]["response_target_hours"] == 0.5 and detail["events"]
    chat = client.post("/api/chat", json={"message": "Which requests are urgent right now?"}).json()
    assert chat["tickets"] and all("sla" in t for t in chat["tickets"])
    cfg = client.get("/api/config").json()
    assert cfg["sla_clock"] == "24x7"
    assert cfg["sla_policy"]["HIGH"] == {"response_hours": 2.0, "resolution_hours": 24.0}


def test_response_clock_ignores_tickets_whose_work_has_started(client):
    """Seeded SD-00002 is IN_PROGRESS: its response clock must not be reported as running."""
    t = client.get("/api/tickets/2").json()
    assert t["status"] == "IN_PROGRESS" and t["sla"]["first_response_at"] is not None
    assert t["sla"]["response_remaining_hours"] is None
