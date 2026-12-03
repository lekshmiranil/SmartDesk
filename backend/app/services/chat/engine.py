"""Chat engine: classify -> query the DB through ticket_service -> compose a grounded answer.

Every number and ticket in a reply comes from a live database query for that message.
There are no canned counts and no canned ticket lists."""
from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from ...models import User
from ...schemas import ChatResponse
from .. import ticket_service as ts
from .base import IntentClassifier, ParsedQuery
from .rules import RuleBasedClassifier

SUGGESTIONS = [
    "Which requests are urgent right now?",
    "Show me all unresolved complaints",
    "How many critical requests are pending?",
    "Which requests have been waiting the longest?",
    "Show high-priority payment complaints",
]


def fmt_duration(hours: float | None) -> str:
    if hours is None:
        return "n/a"
    if hours < 1:
        return f"{int(hours * 60)}m"
    if hours < 48:
        return f"{int(hours)}h"
    return f"{int(hours // 24)}d {int(hours % 24)}h"


def _chips(f: ts.TicketFilters, users: dict[int, User]) -> list[str]:
    """Show the employee exactly how their question was interpreted (transparency)."""
    chips = []
    if f.priorities:
        chips.append("Priority: " + " / ".join(p.value for p in f.priorities))
    if f.statuses:
        chips.append("Status: " + " / ".join(s.value.replace("_", " ") for s in f.statuses))
    if f.unresolved_only:
        chips.append("Unresolved only")
    if f.category:
        chips.append(f"Category: {f.category}")
    if f.escalated_only:
        chips.append("Escalated")
    if f.unassigned:
        chips.append("Unassigned")
    if f.assignee_id and f.assignee_id in users:
        chips.append(f"Assigned to: {users[f.assignee_id].name}")
    return chips


def _describe(f: ts.TicketFilters, users: dict[int, User], singular: bool = False) -> str:
    """Noun phrase for answers, e.g. 'critical pending payments requests'."""
    words: list[str] = []
    if f.escalated_only:
        words.append("escalated")
    if f.priorities:
        words.append("/".join(p.value.lower() for p in f.priorities))
    if f.statuses:
        words.append("/".join(s.value.lower().replace("_", " ") for s in f.statuses))
    elif f.unresolved_only:
        words.append("unresolved")
    if f.unassigned:
        words.append("unassigned")
    if f.category:
        words.append(f.category.lower())
    words.append("request" if singular else "requests")
    phrase = " ".join(words)
    if f.assignee_id and f.assignee_id in users:
        phrase += f" assigned to {users[f.assignee_id].name}"
    return phrase


class ChatEngine:
    def __init__(self, classifier: IntentClassifier | None = None):
        self.classifier = classifier or RuleBasedClassifier()

    def answer(self, db: Session, message: str) -> ChatResponse:
        users = list(db.scalars(select(User)))
        parsed = self.classifier.parse(message, users)
        if parsed is None:
            return ChatResponse(
                understood=False,
                intent="UNKNOWN",
                answer="I couldn't understand that question. Could you rephrase it? "
                       "I can look up tickets by priority, status, category or waiting time.",
                filters=[],
                suggestions=SUGGESTIONS,
            )
        return self._run(db, parsed, {u.id: u for u in users})

    def _run(self, db: Session, q: ParsedQuery, users: dict[int, User]) -> ChatResponse:
        f = q.filters
        chips = _chips(f, users)

        if q.intent == "LONGEST_WAITING":
            tickets = ts.longest_waiting(db, f, q.limit)
            if not tickets:
                return ChatResponse(understood=True, intent=q.intent, filters=chips, count=0,
                                    answer="There are no open requests matching that right now.")
            out = ts.serialize_many(db, tickets)
            top = out[0]
            answer = (
                f"Here are the {len(out)} open requests that have waited the longest. "
                f"The oldest is {top.ticket_number} ({top.customer_name}, {top.priority.value}), "
                f"open for {fmt_duration(top.open_hours)}."
            )
            return ChatResponse(understood=True, intent=q.intent, answer=answer, filters=chips,
                                count=len(out), tickets=out)

        total = ts.count_tickets(db, f)
        tickets, _ = ts.list_tickets(db, f, page_size=q.limit) if total else ([], 0)
        out = ts.serialize_many(db, tickets)

        if q.intent == "COUNT":
            verb = "is" if total == 1 else "are"
            answer = f"There {verb} {total} {_describe(f, users, singular=total == 1)}."
            if out:
                answer += f" The most urgent {'one is' if len(out) == 1 else f'{len(out)} are'} shown below."
            return ChatResponse(understood=True, intent=q.intent, answer=answer, filters=chips, count=total, tickets=out)

        if not out:
            return ChatResponse(understood=True, intent=q.intent, filters=chips, count=0,
                                answer=f"I found no {_describe(f, users)}.")
        answer = f"I found {total} {_describe(f, users, singular=total == 1)}."
        if total > len(out):
            answer += f" Showing the {len(out)} most urgent (by priority, then time waiting)."
        if any(t.is_escalated for t in out):
            answer += " Some are escalated: they have been open past the escalation threshold."
        return ChatResponse(understood=True, intent=q.intent, answer=answer, filters=chips, count=total, tickets=out)


engine = ChatEngine()
