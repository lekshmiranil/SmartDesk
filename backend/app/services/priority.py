"""Explainable, impact-based priority engine.

Why not just keywords?
    Keywords alone are brittle ("fraud" in "this is not fraud" would be CRITICAL). Instead the
    engine scores four *impact dimensions* from 0-100, each with its own signals:

        SECURITY    - breaches, account takeover, phishing
        FINANCIAL   - fraud, money lost, wrong charges, amounts at stake (parsed from text)
        DISRUPTION  - outages; scope (one customer vs. everyone) changes the score
        CUSTOMER    - lockouts, payment failures, refund delay (measured in days), complaints

    The ticket's *category* provides a baseline so the structured data an employee chose also
    counts, and the free text can raise it. Per dimension we keep the strongest signal (so
    repeating a word never inflates the score); the final score is

        score = strongest dimension + 25% of the second strongest      (capped at 100)

    so issues hurting on several fronts rank higher than single-front ones. Optional
    modifiers (legal threats, churn risk, repeat contact) add a small bump.

    Thresholds:  >=80 CRITICAL | >=55 HIGH | >=30 MEDIUM | otherwise LOW

    Every signal that fired is turned into the human-readable `priority_reason`, and the
    result is only a *recommendation*: employees can override it (see ticket_service).

Known limitations (worth stating openly in a review): English only, regex-based, simple
negation handling (looks ~3 words back). The `classify` function is the single seam to swap
for an ML/LLM classifier later without touching the rest of the app.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

from ..models import Priority

CRITICAL_THRESHOLD = 80
HIGH_THRESHOLD = 55
MEDIUM_THRESHOLD = 30
SECOND_DIMENSION_WEIGHT = 0.25

DIMENSION_LABELS = {
    "security": "Security risk",
    "financial": "Financial impact",
    "disruption": "Service disruption",
    "customer": "Customer impact",
}


@dataclass
class Signal:
    dimension: str
    points: float
    label: str
    evidence: str | None = None

    def describe(self) -> str:
        return f"{self.label} ('{self.evidence}')" if self.evidence else self.label


@dataclass
class PriorityResult:
    priority: Priority
    score: float
    reason: str
    signals: list[Signal] = field(default_factory=list)


# --- Category baselines: (dimension, points). A category alone never makes CRITICAL. ---------
CATEGORY_BASELINE: dict[str, tuple[str, float]] = {
    "Fraud": ("financial", 60),
    "Security": ("security", 60),
    "Service Outage": ("disruption", 50),
    "Payments": ("customer", 45),
    "Account Access": ("customer", 45),
    "Refunds": ("customer", 35),
    "Technical": ("customer", 25),
    "Complaint": ("customer", 30),
    "General Enquiry": ("customer", 5),
    "Profile Update": ("customer", 5),
}
CATEGORIES = list(CATEGORY_BASELINE)

_NEGATION = re.compile(r"\b(no|not|without|never|false|ruled out|isn'?t|wasn'?t)\s+(?:\w+\s+){0,2}$", re.I)


@dataclass(frozen=True)
class Rule:
    dimension: str
    points: float
    label: str
    pattern: re.Pattern
    negatable: bool = True

    @staticmethod
    def of(dimension: str, points: float, label: str, pattern: str, negatable: bool = True) -> "Rule":
        return Rule(dimension, points, label, re.compile(pattern, re.I), negatable)


RULES: list[Rule] = [
    # ---- SECURITY ----
    Rule.of("security", 90, "Possible security breach / data leak",
            r"\b(data (?:breach|leak)|breach(?:ed)?|leaked|ransomware|malware|compromised (?:system|server|database))\b"),
    Rule.of("security", 85, "Account takeover indicators",
            r"\b(hacked|account (?:was |has been )?(?:taken over|compromised)|unauthori[sz]ed (?:access|log-?in|sign-?in)"
            r"|someone (?:else )?(?:logged|accessed)|password (?:was )?changed without)\b"),
    Rule.of("security", 55, "Suspicious activity / phishing",
            r"\b(phishing|scam|suspicious (?:email|link|login|activity|message|call))\b"),
    # ---- FINANCIAL ----
    Rule.of("financial", 90, "Suspected financial fraud",
            r"\b(fraud(?:ulent)?|unauthori[sz]ed (?:transaction|payment|charge|withdrawal|debit)|identity theft"
            r"|stolen (?:card|money|identity)|(?:did(?:n't| not)|never) (?:make|authori[sz]e|initiate|approve)"
            r"|unrecogni[sz]ed (?:transaction|charge|payment|debit))\b"),
    Rule.of("financial", 60, "Duplicate / incorrect charge",
            r"\b(charged (?:twice|double|two times)|double[- ]charged|duplicate (?:charge|payment|debit)|overcharged"
            r"|wrong amount (?:charged|debited))\b"),
    Rule.of("financial", 55, "Money reported missing or lost",
            r"\b(lost (?:my )?(?:money|funds)|money (?:is |was )?(?:missing|gone|deducted)|funds? (?:missing|deducted))\b"),
    # ---- CUSTOMER IMPACT ----
    Rule.of("customer", 60, "Account lockout (customer cannot access account)",
            r"\b(locked out|account (?:is |has been |got )?(?:locked|blocked|suspended|frozen|disabled)"
            r"|(?:cannot|can't|unable to) (?:log ?in|sign ?in|access my account))\b"),
    Rule.of("customer", 60, "Payment failure",
            r"\b(payment (?:failed|failure|declined|stuck|not (?:going|went) through)|transaction (?:failed|declined|stuck)"
            r"|card (?:declined|rejected)|unable to pay)\b"),
    Rule.of("customer", 35, "Delayed response from support",
            r"\b(no (?:reply|response|update)|(?:haven'?t|have not|hasn'?t|has not) (?:heard|received)|still waiting|not responded|been ignored"
            r"|delayed response|following up|follow-up)\b"),
    Rule.of("customer", 30, "General service complaint",
            r"\b(complain\w*|unhappy|dissatisfied|poor service|rude|unacceptable|disappointed|terrible|worst)\b"),
    Rule.of("customer", 30, "Non-critical technical issue",
            r"\b(bug|glitch|not (?:loading|syncing|displaying)|slow|typo|formatting|display issue)\b"),
    Rule.of("customer", 10, "Minor request / enquiry",
            r"\b((?:update|change|edit) (?:my )?(?:profile|address|phone|number|email|name|details|preferences)"
            r"|how (?:do|can|to)|enquiry|inquiry|question about|information about|wondering)\b", negatable=False),
]

# Small bumps for context that raises urgency; only applied when the base score is >= MEDIUM.
MODIFIERS: list[tuple[str, int, re.Pattern]] = [
    ("Legal / regulator threat", 10, re.compile(r"\b(lawyer|legal action|sue|ombudsman|regulator|court)\b", re.I)),
    ("Churn risk (customer threatens to leave)", 5,
     re.compile(r"\b(cancel(?:l?ing)? (?:my )?(?:account|subscription|service)|close my account|switch(?:ing)? (?:to|bank))\b", re.I)),
    ("Repeat contact", 5, re.compile(r"\b(third time|again|several times|repeatedly|multiple times|twice already)\b", re.I)),
]

_AMOUNT = re.compile(
    r"(?:[$₹€£]|\b(?:rs\.?|inr|usd|eur|gbp)\s?)\s?(\d[\d,]*(?:\.\d+)?)\s?(k\b)?", re.I
)
_LOSS_CONTEXT = re.compile(r"\b(lost|fraud\w*|unauthori[sz]ed|stolen|deducted|missing|stole|drained|withdrawn)\b", re.I)
_DISRUPTION = re.compile(
    r"\b(outage|down|unavailable|not (?:working|responding)|unable to (?:access|use|transfer))\b", re.I)
_WIDESPREAD = re.compile(
    r"\b(widespread|nationwide|company-wide|everyone|all (?:of )?(?:our |the )?(?:customers|users|clients|branches|regions)"
    r"|(?:many|multiple|several|hundreds of|thousands of|dozens of) (?:customers|users|clients|accounts|branches|regions))\b", re.I)
_REFUND = re.compile(r"\brefund", re.I)
_DURATION = re.compile(r"(\d+)\s*(day|week|month)s?", re.I)


def _is_negated(text: str, start: int) -> bool:
    return bool(_NEGATION.search(text[max(0, start - 30):start]))


def _parse_amounts(text: str) -> list[float]:
    amounts = []
    for m in _AMOUNT.finditer(text):
        value = float(m.group(1).replace(",", ""))
        if m.group(2):
            value *= 1000
        amounts.append(value)
    return amounts


def _custom_signals(text: str) -> list[Signal]:
    """Signals that need more than one regex: amounts, outage scope, refund delay length."""
    signals: list[Signal] = []

    # Money at stake. Large amounts + loss language = major financial loss.
    amounts = _parse_amounts(text)
    if amounts:
        biggest = max(amounts)
        has_loss = bool(_LOSS_CONTEXT.search(text))
        evidence = f"{biggest:,.0f}"
        if biggest >= 10_000 and has_loss:
            signals.append(Signal("financial", 90, "Major financial loss", evidence))
        elif biggest >= 10_000:
            signals.append(Signal("financial", 60, "Large amount involved", evidence))
        elif biggest >= 1_000:
            signals.append(Signal("financial", 40, "Significant amount involved", evidence))

    # Service disruption: scope decides whether this is widespread (CRITICAL) or individual.
    disruption = _DISRUPTION.search(text)
    if disruption and not _is_negated(text, disruption.start()):
        scope = _WIDESPREAD.search(text)
        if scope:
            signals.append(Signal("disruption", 90, "Widespread service outage", scope.group(0)))
        elif re.search(r"\boutage\b", text, re.I):
            signals.append(Signal("disruption", 65, "Service outage (scope unclear)", disruption.group(0)))
        else:
            signals.append(Signal("disruption", 55, "Service disruption affecting a customer", disruption.group(0)))

    # Refund delay: severity depends on how long the customer has waited.
    if _REFUND.search(text):
        days = 0
        for m in _DURATION.finditer(text):
            n, unit = int(m.group(1)), m.group(2).lower()
            days = max(days, n * {"day": 1, "week": 7, "month": 30}[unit])
        if days >= 14:
            signals.append(Signal("customer", 60, f"Significant refund delay (~{days} days)", f"{days} days"))
        elif days >= 7:
            signals.append(Signal("customer", 45, f"Refund delayed (~{days} days)", f"{days} days"))
    return signals


def _collect_signals(category: str, text: str) -> list[Signal]:
    signals: list[Signal] = []
    baseline = CATEGORY_BASELINE.get(category)
    if baseline:
        signals.append(Signal(baseline[0], baseline[1], f"Category '{category}' baseline"))

    for rule in RULES:
        for m in rule.pattern.finditer(text):
            if rule.negatable and _is_negated(text, m.start()):
                continue
            signals.append(Signal(rule.dimension, rule.points, rule.label, m.group(0).lower()))
            break  # one hit per rule is enough
    signals.extend(_custom_signals(text))
    return signals


def _to_priority(score: float) -> Priority:
    if score >= CRITICAL_THRESHOLD:
        return Priority.CRITICAL
    if score >= HIGH_THRESHOLD:
        return Priority.HIGH
    if score >= MEDIUM_THRESHOLD:
        return Priority.MEDIUM
    return Priority.LOW


def classify(subject: str, description: str, category: str) -> PriorityResult:
    """Return the recommended priority with score and a plain-English reason."""
    text = f"{subject}. {description}"
    signals = _collect_signals(category, text)

    # Strongest signal per dimension.
    best: dict[str, Signal] = {}
    for s in signals:
        if s.dimension not in best or s.points > best[s.dimension].points:
            best[s.dimension] = s
    ranked = sorted(best.values(), key=lambda s: s.points, reverse=True)

    score = ranked[0].points if ranked else 0.0
    if len(ranked) > 1:
        score += SECOND_DIMENSION_WEIGHT * ranked[1].points

    modifiers_hit: list[str] = []
    if score >= MEDIUM_THRESHOLD:
        for label, bump, pattern in MODIFIERS:
            if pattern.search(text):
                score += bump
                modifiers_hit.append(f"{label} (+{bump})")
    score = round(min(score, 100.0), 1)
    priority = _to_priority(score)

    return PriorityResult(priority, score, _explain(priority, score, ranked, modifiers_hit), signals)


def _explain(priority: Priority, score: float, ranked: list[Signal], modifiers: list[str]) -> str:
    if not ranked:
        return f"{priority.value} (score {score}): no risk indicators found; treated as a routine request."
    primary = ranked[0]
    parts = [f"{priority.value} (score {score}). Main driver: {DIMENSION_LABELS[primary.dimension]} - {primary.describe()}."]
    others = [f"{DIMENSION_LABELS[s.dimension]} - {s.describe()}" for s in ranked[1:] if s.points >= 30]
    if others:
        parts.append("Also considered: " + "; ".join(others) + ".")
    if modifiers:
        parts.append("Adjustments: " + ", ".join(modifiers) + ".")
    return " ".join(parts)
