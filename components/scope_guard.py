"""components/scope_guard.py — enforce the reschedule-only mutating limit.

ONE concern (deterministic, a hard limit): given a structured intent, decide how
the flow may proceed. The owned rule: **only `reschedule` may mutate the
scheduler.** Every other mutating action (cancel, new booking, detail change, …)
is refused gracefully with a pointer to the clinic.

Routes:
  - "reschedule" → allow the mutating reschedule flow
  - "info"       → allow a READ-ONLY answer (admin FAQ via RAG); never mutates
  - "refuse"     → graceful refusal + clinic pointer (any other / unknown action)

This is the structural backstop behind the scope non-goals: the
agent cannot create a new appointment or cancel-without-rebook, because no route
other than `reschedule` reaches reschedule_writer.
"""
from __future__ import annotations

from dataclasses import dataclass

REFUSAL_MESSAGE = (
    "I can help you move (reschedule) an existing appointment. For new bookings, "
    "cancellations, or other changes, please contact the clinic directly."
)

_INFO_ACTIONS = {"question", "info", "faq"}


@dataclass
class ScopeDecision:
    route: str            # "reschedule" | "info" | "refuse"
    allowed: bool         # convenience: route != "refuse"
    message: str | None   # patient-facing refusal text when refused


def check_scope(intent: dict | None) -> ScopeDecision:
    action = (intent or {}).get("action")
    if action == "reschedule":
        return ScopeDecision("reschedule", True, None)
    if action in _INFO_ACTIONS:
        return ScopeDecision("info", True, None)
    # cancel, book_new, update_details, out_of_scope, unknown, None → refuse
    return ScopeDecision("refuse", False, REFUSAL_MESSAGE)
