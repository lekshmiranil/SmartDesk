"""Lightweight rule-based intent + entity extraction (no external API, fully deterministic).

Pipeline: normalise text -> extract entities (priority, status, category, assignee, flags)
-> choose an intent (COUNT / LONGEST_WAITING / LIST). If nothing meaningful is found we
return None and the engine asks the employee to rephrase, rather than guessing."""
from __future__ import annotations

import re

from ...models import Priority, Role, Status, User
from ..ticket_service import TicketFilters
from .base import ParsedQuery

_PRIORITY_PATTERNS: list[tuple[Priority, re.Pattern]] = [
    (Priority.CRITICAL, re.compile(r"\bcritical\b", re.I)),
    (Priority.HIGH, re.compile(r"\bhigh\b", re.I)),
    (Priority.MEDIUM, re.compile(r"\b(medium|moderate)\b", re.I)),
    (Priority.LOW, re.compile(r"\blow\b", re.I)),
]
_URGENT = re.compile(r"\b(urgent\w*|asap|emergenc\w+|top priority)\b", re.I)
_ATTENTION = re.compile(r"\b(immediate\w*|need(?:s|ing)? (?:attention|action)|require[sd]? (?:immediate )?attention|attention)\b", re.I)
_ESCALATED = re.compile(r"\b(escalat\w+|overdue)\b", re.I)

_STATUS_PATTERNS: list[tuple[Status, re.Pattern]] = [
    (Status.IN_PROGRESS, re.compile(r"\b(in[- ]progress|being (?:worked|handled)|working on|ongoing)\b", re.I)),
    (Status.PENDING, re.compile(r"\b(pending|not started|untouched|new)\b", re.I)),
    (Status.RESOLVED, re.compile(r"\b(resolved|closed|completed|solved|done)\b", re.I)),
]
_UNRESOLVED = re.compile(r"\b(unresolved|unsolved|outstanding|still open|open|not (?:yet )?resolved)\b", re.I)

# "complaint(s)" is deliberately NOT a category: employees use it as a generic word for a ticket.
_CATEGORY_PATTERNS: list[tuple[str, re.Pattern]] = [
    ("Fraud", re.compile(r"\b(fraud\w*|scam\w*)\b", re.I)),
    ("Security", re.compile(r"\b(security|breach\w*|hack\w*)\b", re.I)),
    ("Refunds", re.compile(r"\brefunds?\b", re.I)),
    ("Payments", re.compile(r"\b(payments?|paying|card)\b", re.I)),
    ("Account Access", re.compile(r"\b(log-?in|locked|lockouts?|password|account access)\b", re.I)),
    ("Service Outage", re.compile(r"\b(outages?|downtime)\b", re.I)),
    ("Technical", re.compile(r"\b(technical|bugs?|glitch\w*)\b", re.I)),
    ("Profile Update", re.compile(r"\bprofile\b", re.I)),
    ("General Enquiry", re.compile(r"\b(enquir\w+|inquir\w+)\b", re.I)),
]

_COUNT = re.compile(r"\b(how many|count|number of|total)\b", re.I)
_LONGEST = re.compile(r"\b(longest|oldest|most overdue|been waiting|waiting the longest|longest[- ]waiting)\b", re.I)
_UNASSIGNED = re.compile(r"\bunassigned\b", re.I)
_NOUN = re.compile(r"\b(tickets?|requests?|issues?|complaints?|cases?|problems?)\b", re.I)
_SHOW_VERB = re.compile(r"\b(show|list|display|give|find|which|what|get|see|any)\b", re.I)


class RuleBasedClassifier:
    def parse(self, message: str, users: list[User]) -> ParsedQuery | None:
        text = message.strip()
        f = TicketFilters()
        understood = False

        # Priority
        priorities = [p for p, pat in _PRIORITY_PATTERNS if pat.search(text)]
        urgent = bool(_URGENT.search(text))
        attention = bool(_ATTENTION.search(text))
        if urgent and not priorities:
            priorities = [Priority.CRITICAL, Priority.HIGH]  # "urgent" = needs action soon
        elif attention and not priorities:
            priorities = [Priority.CRITICAL]  # "immediate attention" = the most severe
        f.priorities = priorities
        understood |= bool(priorities)
        if urgent or attention:
            f.unresolved_only = True  # urgency only makes sense for open work

        # Status
        statuses = [s for s, pat in _STATUS_PATTERNS if pat.search(text)]
        if _UNRESOLVED.search(text):
            f.unresolved_only = True
            understood = True
        if statuses:
            f.statuses = statuses
            understood = True
        if Status.RESOLVED in f.statuses:
            f.unresolved_only = False

        # Category, escalation flag, assignee
        for name, pat in _CATEGORY_PATTERNS:
            if pat.search(text):
                f.category = name
                understood = True
                break
        if _ESCALATED.search(text):
            f.escalated_only = True
            understood = True
        if _UNASSIGNED.search(text):
            f.unassigned = True
            f.unresolved_only = True
            understood = True
        for u in users:
            if u.role != Role.ADMIN and re.search(rf"\b{re.escape(u.name.split()[0])}\b", text, re.I):
                f.assignee_id = u.id
                understood = True
                break

        # Intent
        is_count = bool(_COUNT.search(text))
        is_longest = bool(_LONGEST.search(text))
        understood |= is_count or is_longest or urgent or attention
        if not understood and _NOUN.search(text) and _SHOW_VERB.search(text):
            understood = True  # "show me all tickets"
        if not understood:
            return None

        if is_longest:
            return ParsedQuery("LONGEST_WAITING", f, limit=5)
        if is_count:
            return ParsedQuery("COUNT", f, limit=5)
        return ParsedQuery("LIST", f, limit=10)
