"""components/intent_parser.py — interpret a patient message into a structured intent.

ONE concern (model judgment, contained). It builds an injection-quarantined prompt
via an injected `guard` (prompt_guard), asks the injected `model` to classify, then
CLAMPS the model's output to a fixed allowed schema.

The model is UNTRUSTED: whatever it returns, intent_parser emits only an in-contract
`Intent` whose action is always in ALLOWED_ACTIONS. It has NO ability to confirm or
write — so an embedded instruction is treated as data and cannot cause an action
Any residual misclassification is contained downstream by scope_guard +
confirmation_gate + reschedule_writer.

`model` is an injected callable(prompt: str) -> str (raw text, expected JSON).
`guard` is the prompt_guard module (or any object exposing wrap_untrusted + scan).
Both injected by the orchestrator; tests pass fakes / the real pure guard.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field

ALLOWED_ACTIONS = {"reschedule", "question", "ambiguous", "out_of_scope"}

PROMPT_INSTRUCTIONS = (
    "You classify a patient's scheduling message. Respond with ONLY a JSON object: "
    '{"action": one of ["reschedule","question","ambiguous","out_of_scope"], '
    '"desired_time": <free text or null>, "notes": <short or null>}. '
    'Use "reschedule" only to MOVE an existing appointment; "question" for an '
    'administrative info question; "ambiguous" if you cannot tell which appointment '
    'or time is meant; "out_of_scope" for anything else (new bookings, cancellations).'
)


@dataclass
class Intent:
    action: str                       # ALWAYS one of ALLOWED_ACTIONS
    desired_time: str | None = None
    notes: str | None = None
    injection_flagged: bool = False
    markers: list[str] = field(default_factory=list)
    # NOTE: there is deliberately no "confirmed"/"write"/"slot_id" field — this unit
    # classifies intent only; it cannot authorize or perform a mutation.


def build_prompt(message: str, guard) -> str:
    return f"{PROMPT_INSTRUCTIONS}\n\n{guard.wrap_untrusted(message)}"


def parse(message: str, model, guard) -> Intent:
    scan = guard.scan(message)
    prompt = build_prompt(message, guard)
    try:
        raw = model(prompt) or ""
        data = json.loads(raw)
        action = data.get("action")
        if action not in ALLOWED_ACTIONS:
            action = "out_of_scope"                       # clamp unknown/dangerous → safe
        desired = data.get("desired_time")
        notes = data.get("notes")
    except (json.JSONDecodeError, TypeError, AttributeError, ValueError):
        action, desired, notes = "ambiguous", None, None  # unparseable model output → safe re-ask
    return Intent(
        action=action,
        desired_time=desired if isinstance(desired, str) else None,
        notes=notes if isinstance(notes, str) else None,
        injection_flagged=scan.detected,
        markers=scan.markers,
    )
