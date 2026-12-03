"""Unit tests for the SLA calculator. Fixed clocks, no database."""
from datetime import datetime, timedelta

import pytest

from app import config
from app.models import Priority, Status
from app.services import sla

T0 = datetime(2026, 1, 1, 0, 0)


def minutes(n):
    return T0 + timedelta(minutes=n)


def ev(priority=Priority.CRITICAL, status=Status.PENDING, now=0, responded=None, resolved=None):
    return sla.evaluate(
        priority, status, T0,
        None if resolved is None else minutes(resolved),
        None if responded is None else minutes(responded),
        minutes(now),
    )


def test_default_targets_match_the_agreed_policy():
    assert sla.targets(Priority.CRITICAL) == (0.5, 4.0)
    assert sla.targets(Priority.HIGH) == (2.0, 24.0)
    assert sla.targets(Priority.MEDIUM) == (8.0, 72.0)
    assert sla.targets(Priority.LOW) == (24.0, 120.0)


def test_pending_response_clock_progression():
    assert ev(now=10).state == sla.ON_TRACK
    r = ev(now=10)
    assert r.active_clock == "RESPONSE" and r.response_remaining_hours == pytest.approx(0.33, abs=0.01)
    assert ev(now=25).state == sla.AT_RISK  # < 25% of the 30 min window left
    late = ev(now=31)
    assert late.state == sla.BREACHED and late.is_overdue and late.response_remaining_hours < 0
    assert late.response_due_at == minutes(30) and late.resolution_due_at == minutes(240)


def test_in_progress_resolution_clock_progression():
    assert ev(status=Status.IN_PROGRESS, responded=20, now=60).state == sla.ON_TRACK
    risk = ev(status=Status.IN_PROGRESS, responded=20, now=210)  # 30 min left of 4h (< 1h)
    assert risk.state == sla.AT_RISK and risk.active_clock == "RESOLUTION"
    over = ev(status=Status.IN_PROGRESS, responded=20, now=270)
    assert over.state == sla.BREACHED and over.is_overdue and over.active_remaining_hours == pytest.approx(-0.5)
    assert over.response_state == sla.MET  # responded in time


def test_late_first_response_is_recorded_but_does_not_make_running_ticket_overdue():
    r = ev(status=Status.IN_PROGRESS, responded=45, now=60)
    assert r.response_state == sla.BREACHED      # visible on the ticket
    assert r.state == sla.ON_TRACK and not r.is_overdue  # only running clocks drive "needs action"


def test_stepping_back_to_pending_keeps_response_satisfied():
    r = ev(status=Status.PENDING, responded=10, now=120)
    assert r.response_state == sla.MET and r.active_clock == "RESOLUTION"


def test_resolved_tickets_are_met_or_breached_never_overdue():
    ok = ev(status=Status.RESOLVED, responded=10, resolved=180, now=1000)
    assert ok.state == sla.MET and not ok.is_overdue and ok.active_clock is None and ok.resolution_remaining_hours is None
    late = ev(status=Status.RESOLVED, responded=10, resolved=300, now=1000)
    assert late.state == sla.BREACHED and not late.is_overdue
    late_response = ev(status=Status.RESOLVED, responded=45, resolved=180, now=1000)
    assert late_response.state == sla.BREACHED  # both targets must be met


def test_each_priority_uses_its_own_targets():
    # 3 hours after creation, unresponded
    assert ev(Priority.CRITICAL, now=180).is_overdue
    assert ev(Priority.HIGH, now=180).is_overdue
    assert not ev(Priority.MEDIUM, now=180).is_overdue
    assert not ev(Priority.LOW, now=180).is_overdue
    assert ev(Priority.LOW, status=Status.IN_PROGRESS, responded=5, now=121 * 60).is_overdue


def test_targets_are_configurable(monkeypatch):
    monkeypatch.setitem(config.SLA_POLICY, "HIGH", (1.0, 2.0))
    r = ev(Priority.HIGH, status=Status.IN_PROGRESS, responded=10, now=121)
    assert r.resolution_target_hours == 2.0 and r.is_overdue
    monkeypatch.setattr(config, "SLA_AT_RISK_FRACTION", 0.5)
    assert ev(Priority.MEDIUM, status=Status.IN_PROGRESS, responded=10, now=60 * 40).state == sla.AT_RISK


def test_config_rejects_invalid_values(monkeypatch):
    monkeypatch.setenv("SMARTDESK_TEST_HOURS", "abc")
    with pytest.raises(ValueError, match="number of hours"):
        config._positive_float("SMARTDESK_TEST_HOURS", 1.0)
    monkeypatch.setenv("SMARTDESK_TEST_HOURS", "-2")
    with pytest.raises(ValueError, match="greater than 0"):
        config._positive_float("SMARTDESK_TEST_HOURS", 1.0)
    monkeypatch.setenv("SMARTDESK_TEST_HOURS", "1.5")
    assert config._positive_float("SMARTDESK_TEST_HOURS", 9.0) == 1.5
    monkeypatch.delenv("SMARTDESK_TEST_HOURS")
    assert config._positive_float("SMARTDESK_TEST_HOURS", 9.0) == 9.0
