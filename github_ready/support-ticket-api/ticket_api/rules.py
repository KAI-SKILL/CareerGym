"""Business policy for already-validated input; independent of HTTP/SQLite."""
from .models import TicketCreate


def classify(ticket: TicketCreate) -> tuple[str, str]:
    if ticket.downtime:
        return "urgent", "downtime"
    if ticket.critical_service:
        priority, reason = "high", "critical_service"
    elif ticket.affected >= 10:
        priority, reason = "high", "affected_threshold"
    else:
        return "normal", "normal"
    if (priority == "high" and ticket.service_state == "maintenance"
            and ticket.maintenance_approved):
        return "normal", "approved_maintenance"
    return priority, reason


ALLOWED_TRANSITIONS = {
    "open": {"in_progress", "resolved"},
    "in_progress": {"open", "resolved"},
    "resolved": {"open"},
}


def can_transition(before: str, after: str) -> bool:
    return before == after or after in ALLOWED_TRANSITIONS[before]
