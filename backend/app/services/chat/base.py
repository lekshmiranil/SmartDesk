"""Chat contracts. The engine depends only on `IntentClassifier`, so swapping the rule-based
parser for an LLM later means writing one new class that returns the same `ParsedQuery`."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Protocol

from ...models import User
from ..ticket_service import TicketFilters


@dataclass
class ParsedQuery:
    intent: str  # LIST | COUNT | LONGEST_WAITING
    filters: TicketFilters = field(default_factory=TicketFilters)
    limit: int = 10


class IntentClassifier(Protocol):
    def parse(self, message: str, users: list[User]) -> ParsedQuery | None:
        """Return a structured query, or None when the message cannot be understood."""
        ...
