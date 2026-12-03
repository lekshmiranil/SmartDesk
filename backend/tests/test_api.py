"""End-to-end API tests against a real (temporary) SQLite database."""
from sqlalchemy import select

NEW = {
    "customer_name": "Test Customer",
    "customer_email": "test@example.com",
    "subject": "Payment failed at checkout",
    "description": "My card payment failed twice when I tried to pay my bill.",
    "category": "Payments",
}


def make_ticket(client, **over):
    r = client.post("/api/tickets", json={**NEW, **over})
    assert r.status_code == 201, r.text
    return r.json()


def test_seed_data_present_and_sorted_by_priority(client):
    page = client.get("/api/tickets?page_size=100").json()
    assert page["total"] >= 30
    ranks = {"CRITICAL": 0, "HIGH": 1, "MEDIUM": 2, "LOW": 3}
    open_items = [t for t in page["items"] if t["status"] != "RESOLVED"]
    assert [ranks[t["priority"]] for t in open_items] == sorted(ranks[t["priority"]] for t in open_items)
    assert page["items"][0]["priority"] == "CRITICAL"


def test_filters_and_search(client):
    crit = client.get("/api/tickets?priority=CRITICAL&status=PENDING").json()
    assert crit["total"] > 0
    assert all(t["priority"] == "CRITICAL" and t["status"] == "PENDING" for t in crit["items"])
    found = client.get("/api/tickets?q=phishing").json()
    assert found["total"] >= 1
    by_id = client.get("/api/tickets?q=SD-00001").json()
    assert by_id["items"][0]["ticket_number"] == "SD-00001"
    assert client.get("/api/tickets?q=%25").json()["total"] == 0  # LIKE wildcards are escaped


def test_create_ticket_is_classified_and_persisted(client):
    t = make_ticket(client)
    assert t["priority"] == "HIGH" and t["status"] == "PENDING" and t["priority_reason"]
    assert client.get(f"/api/tickets/{t['id']}").json()["subject"] == NEW["subject"]


def test_create_validation(client):
    assert client.post("/api/tickets", json={**NEW, "category": "Nope"}).status_code == 422
    assert client.post("/api/tickets", json={**NEW, "customer_email": "bad"}).status_code == 422
    assert client.get("/api/tickets/999999").status_code == 404


def test_lifecycle_rules(client):
    t = make_ticket(client)
    tid = t["id"]
    # cannot skip IN_PROGRESS
    assert client.patch(f"/api/tickets/{tid}/status", json={"status": "RESOLVED", "resolution_notes": "done done"}).status_code == 409
    assert client.patch(f"/api/tickets/{tid}/status", json={"status": "IN_PROGRESS", "actor_id": 1}).status_code == 200
    # resolving needs notes
    assert client.patch(f"/api/tickets/{tid}/status", json={"status": "RESOLVED"}).status_code == 409
    r = client.patch(f"/api/tickets/{tid}/status", json={"status": "RESOLVED", "resolution_notes": "Fixed the gateway", "actor_id": 1})
    body = r.json()
    assert r.status_code == 200 and body["status"] == "RESOLVED" and body["resolved_at"] and body["open_hours"] is None
    # chronological timeline: created -> start of work (auto-assign + status) -> resolved
    assert [(e["field"], e["new_value"]) for e in body["events"]][-1] == ("status", "RESOLVED")
    assert body["events"][0]["field"] == "created"
    # reopen clears resolved_at
    r = client.patch(f"/api/tickets/{tid}/status", json={"status": "IN_PROGRESS"}).json()
    assert r["resolved_at"] is None


def test_priority_override_keeps_system_recommendation(client):
    tid = make_ticket(client)["id"]
    assert client.patch(f"/api/tickets/{tid}/priority", json={"priority": "CRITICAL"}).status_code == 422  # reason required
    r = client.patch(f"/api/tickets/{tid}/priority", json={"priority": "CRITICAL", "reason": "VIP customer", "actor_id": 4}).json()
    assert r["priority"] == "CRITICAL" and r["system_priority"] == "HIGH" and r["priority_overridden"] and r["override_reason"] == "VIP customer"
    back = client.patch(f"/api/tickets/{tid}/priority", json={"priority": "HIGH", "reason": "No longer needed"}).json()
    assert back["priority_overridden"] is False


def test_assignment(client):
    tid = make_ticket(client)["id"]
    r = client.patch(f"/api/tickets/{tid}/assign", json={"assignee_id": 2, "actor_id": 4}).json()
    assert r["assignee"]["id"] == 2
    assert client.patch(f"/api/tickets/{tid}/assign", json={"assignee_id": 5}).status_code == 409  # admin
    assert client.patch(f"/api/tickets/{tid}/assign", json={"assignee_id": 999}).status_code == 404


def test_unresolved_endpoint_excludes_resolved(client):
    page = client.get("/api/tickets/unresolved?page_size=100").json()
    assert page["total"] > 0 and all(t["status"] != "RESOLVED" for t in page["items"])


def test_dashboard_stats_match_database(client):
    from app.database import SessionLocal
    from app.models import Status, Ticket
    s = client.get("/api/dashboard/stats").json()
    with SessionLocal() as db:
        rows = list(db.scalars(select(Ticket)))
    assert s["total"] == len(rows)
    assert s["pending"] == sum(t.status == Status.PENDING for t in rows)
    assert s["in_progress"] == sum(t.status == Status.IN_PROGRESS for t in rows)
    assert s["unresolved"] == s["pending"] + s["in_progress"]
    assert s["critical_open"] == sum(t.priority.value == "CRITICAL" and t.status != Status.RESOLVED for t in rows)
    assert sum(b["count"] for b in s["priority_distribution"]) == s["total"]


def test_chat_queries_hit_database(client):
    r = client.post("/api/chat", json={"message": "How many critical requests are pending?"}).json()
    expected = client.get("/api/tickets?priority=CRITICAL&status=PENDING").json()["total"]
    assert r["understood"] and r["intent"] == "COUNT" and r["count"] == expected and str(expected) in r["answer"]

    r = client.post("/api/chat", json={"message": "Which requests have been waiting the longest?"}).json()
    hours = [t["open_hours"] for t in r["tickets"]]
    assert r["intent"] == "LONGEST_WAITING" and hours == sorted(hours, reverse=True) and hours[0] > 0

    r = client.post("/api/chat", json={"message": "Show me high-priority payment complaints"}).json()
    assert r["tickets"] and all(t["priority"] == "HIGH" and t["category"] == "Payments" for t in r["tickets"])

    r = client.post("/api/chat", json={"message": "Show requests currently in progress"}).json()
    assert r["tickets"] and all(t["status"] == "IN_PROGRESS" for t in r["tickets"])

    r = client.post("/api/chat", json={"message": "Which requests are urgent right now?"}).json()
    assert r["tickets"] and all(t["priority"] in ("CRITICAL", "HIGH") and t["status"] != "RESOLVED" for t in r["tickets"])


def test_chat_asks_to_rephrase_when_not_understood(client):
    r = client.post("/api/chat", json={"message": "what is the weather like"}).json()
    assert r["understood"] is False and "rephrase" in r["answer"].lower() and r["suggestions"]
