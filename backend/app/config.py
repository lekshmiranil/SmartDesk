"""Central configuration. Everything is overridable via environment variables so the
same code runs against SQLite locally and PostgreSQL in production."""
import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent

# e.g. postgresql+psycopg://user:pass@host/smartdesk  -- the only change needed to migrate.
DATABASE_URL = os.getenv("SMARTDESK_DATABASE_URL", f"sqlite:///{BASE_DIR / 'smartdesk.db'}")

# A CRITICAL ticket still unresolved after this many hours is flagged as "escalated".
ESCALATION_CRITICAL_HOURS = float(os.getenv("SMARTDESK_ESCALATION_CRITICAL_HOURS", "4"))
# Optional softer threshold for HIGH tickets (0 disables).
ESCALATION_HIGH_HOURS = float(os.getenv("SMARTDESK_ESCALATION_HIGH_HOURS", "0"))


def _positive_float(name: str, default: float) -> float:
    raw = os.getenv(name)
    if raw is None:
        return default
    try:
        value = float(raw)
    except ValueError:
        raise ValueError(f"{name} must be a number of hours, got {raw!r}") from None
    if value <= 0:
        raise ValueError(f"{name} must be greater than 0, got {value}")
    return value


# ---- SLA policy ------------------------------------------------------------------------------
# (first-response hours, resolution hours) per priority. Override with environment variables, e.g.
#   SMARTDESK_SLA_HIGH_RESPONSE_HOURS=1   SMARTDESK_SLA_HIGH_RESOLUTION_HOURS=12
# IMPORTANT: the prototype runs a 24/7 clock (calendar hours). Business hours, weekends, holidays
# and "waiting on customer" pauses are NOT modelled.
_SLA_DEFAULTS = {  # priority: (response_hours, resolution_hours)
    "CRITICAL": (0.5, 4.0),
    "HIGH": (2.0, 24.0),
    "MEDIUM": (8.0, 72.0),
    "LOW": (24.0, 120.0),
}
SLA_POLICY: dict[str, tuple[float, float]] = {
    p: (
        _positive_float(f"SMARTDESK_SLA_{p}_RESPONSE_HOURS", resp),
        _positive_float(f"SMARTDESK_SLA_{p}_RESOLUTION_HOURS", resol),
    )
    for p, (resp, resol) in _SLA_DEFAULTS.items()
}
# A running clock is "at risk" once less than this fraction of its window remains.
SLA_AT_RISK_FRACTION = _positive_float("SMARTDESK_SLA_AT_RISK_FRACTION", 0.25)
SLA_CLOCK = "24x7"

CORS_ORIGINS = os.getenv(
    "SMARTDESK_CORS_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173"
).split(",")
