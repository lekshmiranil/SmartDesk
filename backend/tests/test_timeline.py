from tests.test_api import make_ticket


def test_timeline_is_chronological_and_complete(client):
    tid = make_ticket(client, assigned_to_id=1)["id"]
    client.patch(f"/api/tickets/{tid}/status", json={"status": "IN_PROGRESS", "actor_id": 1})
    client.patch(f"/api/tickets/{tid}/priority", json={"priority": "CRITICAL", "reason": "VIP customer", "actor_id": 4})
    client.patch(f"/api/tickets/{tid}/assign", json={"assignee_id": 2, "actor_id": 4})
    client.patch(f"/api/tickets/{tid}/status", json={"status": "RESOLVED", "resolution_notes": "All fixed", "actor_id": 2})

    events = client.get(f"/api/tickets/{tid}").json()["events"]
    stamps = [e["created_at"] for e in events]
    assert stamps == sorted(stamps), "events must be oldest -> newest"
    assert [e["field"] for e in events] == ["created", "assignee", "status", "priority", "assignee", "status"]
    assert events[1]["new_value"] == "Priya Sharma" and events[1]["note"] == "Assigned on creation"
    assert events[3]["actor"]["name"] == "Daniel Brooks" and events[3]["note"] == "VIP customer"


def test_activity_feed_is_newest_first(client):
    feed = client.get("/api/activity?limit=10").json()
    stamps = [e["created_at"] for e in feed]
    assert stamps == sorted(stamps, reverse=True)  # global audit log keeps newest-first (unchanged contract)


def test_seeded_assigned_tickets_have_assignment_event(client):
    seeded = client.get("/api/tickets/2").json()  # SD-00002: seeded, assigned to Marcus
    assert any(e["field"] == "assignee" for e in seeded["events"])
