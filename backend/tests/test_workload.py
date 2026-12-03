from tests.test_api import make_ticket


def report(client):
    r = client.get("/api/workload")
    assert r.status_code == 200
    return r.json()


def by_id(rep):
    return {e["user_id"]: e for e in rep["employees"]}


def test_workload_totals_match_dashboard_and_ticket_filters(client):
    rep = report(client)
    stats = client.get("/api/dashboard/stats").json()
    assert rep["total_open"] == stats["unresolved"]
    assert sum(e["open"] for e in rep["employees"]) + rep["unassigned"]["open"] == rep["total_open"]

    for e in rep["employees"]:  # same answer as the existing list endpoint, per person
        listed = client.get(f"/api/tickets?assignee_id={e['user_id']}&unresolved_only=true").json()["total"]
        overdue = client.get(f"/api/tickets?assignee_id={e['user_id']}&sla=breached").json()["total"]
        assert e["open"] == listed and e["sla_overdue"] == overdue
        assert e["pending"] + e["in_progress"] == e["open"]
        assert e["critical_open"] + e["high_open"] + e["medium_open"] + e["low_open"] == e["open"]
    unassigned = client.get("/api/tickets?unassigned=true&unresolved_only=true").json()["total"]
    assert rep["unassigned"]["open"] == unassigned and rep["unassigned"]["load"] is None
    assert abs(sum(e["share_pct"] for e in rep["employees"]) + rep["unassigned"]["share_pct"] - 100) < 0.5


def test_admins_are_excluded_and_rows_sorted_by_load(client):
    rep = report(client)
    names = [e["name"] for e in rep["employees"]]
    assert "Elena Rossi" not in names  # administrator: not assignable
    opens = [e["open"] for e in rep["employees"]]
    assert opens == sorted(opens, reverse=True)
    assert all(e["oldest_open_hours"] is None or e["oldest_open_hours"] >= 0 for e in rep["employees"])


def test_reassigning_moves_exactly_one_ticket(client):
    tid = make_ticket(client, assigned_to_id=1)["id"]
    before = by_id(report(client))
    client.patch(f"/api/tickets/{tid}/assign", json={"assignee_id": 2, "actor_id": 4})
    after = by_id(report(client))
    assert after[1]["open"] == before[1]["open"] - 1
    assert after[2]["open"] == before[2]["open"] + 1
    client.patch(f"/api/tickets/{tid}/assign", json={"assignee_id": None, "actor_id": 4})
    assert report(client)["unassigned"]["open"] >= 1


def test_resolving_removes_ticket_from_open_workload(client):
    tid = make_ticket(client, assigned_to_id=3)["id"]
    before = by_id(report(client))[3]
    client.patch(f"/api/tickets/{tid}/status", json={"status": "IN_PROGRESS", "actor_id": 3})
    client.patch(f"/api/tickets/{tid}/status", json={"status": "RESOLVED", "resolution_notes": "Sorted out", "actor_id": 3})
    after = by_id(report(client))[3]
    assert after["open"] == before["open"] - 1 and after["resolved"] == before["resolved"] + 1


def test_load_flags_and_least_loaded_suggestion(client):
    rep = report(client)
    avg = rep["team_average_open"]
    for e in rep["employees"]:
        if avg > 0 and e["open"] >= 1.5 * avg + 0.1:  # 0.1 absorbs the 1-decimal rounding of avg
            assert e["load"] == "HIGH"
        if e["load"] == "LOW":
            assert e["open"] <= 0.5 * avg + 0.1
    agents = [e for e in rep["employees"] if e["role"] == "AGENT"]
    least = min(agents, key=lambda e: (e["open"], e["critical_open"], e["name"]))
    assert rep["least_loaded_user_id"] == least["user_id"]  # never a manager
    assert avg == round(sum(e["open"] for e in agents) / len(agents), 1)  # average is over agents
