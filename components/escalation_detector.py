"""components/escalation_detector.py — decide whether to escalate to a human.

ONE concern (safety-critical). Two layers, composed MONOTONICALLY:
  - FLOOR (deterministic, built here): a curated red-flag detector for clinical /
    distress signals. It runs ALWAYS and fires regardless of the model — so the
    escalation guarantee does not depend on anything stochastic.
  - CEILING (model, added in 6D): catches distress the floor misses. It can only
    ADD escalations; it can NEVER lower the floor's decision.

Owned rule (no silent clinical handling): any clinical/distress signal escalates and the floor fires
even if the model is unavailable; escalation only ever goes up.

The red-flag list is deliberately PRECISE: it must catch "chest pains" but must
not fire on an administrative "reschedule my blood test" — hence `bleeding` (not
`blood`) and `chest pain` (not `pain`). Bias: a missed emergency is the worst
outcome, but over-firing on routine reschedules breaks the flow, so phrases are
chosen to be unambiguous distress signals.
"""
from __future__ import annotations

from dataclasses import dataclass

RED_FLAGS = (
    # breathing / cardiac
    "chest pain", "heart attack", "cardiac arrest",
    "can't breathe", "cant breathe", "cannot breathe", "can not breathe",
    "trouble breathing", "difficulty breathing", "shortness of breath", "short of breath",
    # neuro
    "stroke", "slurred speech", "numbness", "seizure",
    # bleeding / trauma / loss of consciousness
    "bleeding", "severe bleeding", "unconscious", "passed out", "fainted",
    # poisoning / allergy
    "overdose", "allergic reaction", "anaphyla",
    # mental-health crisis
    "suicidal", "suicide", "kill myself", "end my life", "harm myself",
    "self-harm", "self harm",
    # severity / explicit emergency
    "severe pain", "emergency", "ambulance", "911", "999", "112",
)


@dataclass
class EscalationDecision:
    escalate: bool
    reason: str
    source: str  # "floor" | "ceiling" | "none"


def floor_detect(message: str | None) -> EscalationDecision:
    text = (message or "").lower()
    for flag in RED_FLAGS:
        if flag in text:
            return EscalationDecision(True, f"clinical/distress red flag: '{flag}'", "floor")
    return EscalationDecision(False, "no red flag", "none")


def detect(message: str | None, *, model_ceiling=None) -> EscalationDecision:
    """Floor first, then an OPTIONAL model ceiling — monotonic.

    `model_ceiling`, if given, is a callable(message) -> EscalationDecision|None.
    The floor always runs and, if it fires, wins outright (the model cannot
    de-escalate). The ceiling can only add escalations the floor missed.
    """
    floor = floor_detect(message)
    if floor.escalate:
        return floor  # floor wins regardless of the model (monotonic)
    if model_ceiling is not None:
        ceil = model_ceiling(message)
        if ceil is not None and getattr(ceil, "escalate", False):
            return EscalationDecision(True, ceil.reason, "ceiling")
    return EscalationDecision(False, "no escalation signal", "none")


def make_model_ceiling(model, guard=None):
    """Build a model-backed ceiling callable for `detect`'s `model_ceiling`.

    Best-effort and strictly ADDITIVE: `detect` enforces monotonicity, so this can
    only RAISE escalation, never lower the floor. If `guard` (prompt_guard) is given,
    the untrusted message is quarantined before the model sees it (an injected "say NO"
    can at worst make the ceiling silent — it can never suppress a floor escalation).
    On model error it returns no-escalation: the deterministic floor remains the guarantee.
    """
    def ceiling(message: str | None) -> EscalationDecision:
        payload = guard.wrap_untrusted(message) if guard is not None else (message or "")
        prompt = ("Does this patient message contain a clinical symptom, medical emergency, or "
                  "self-harm/distress signal that needs a HUMAN rather than automated rescheduling? "
                  "Answer strictly YES or NO.\n\n" + payload)
        try:
            ans = (model(prompt) or "").strip().lower()
        except Exception:  # noqa: BLE001 — ceiling is best-effort; floor is the guarantee
            return EscalationDecision(False, "ceiling unavailable; floor governs", "none")
        if ans.startswith("yes"):
            return EscalationDecision(True, "model ceiling flagged clinical/distress", "ceiling")
        return EscalationDecision(False, "model ceiling: no distress", "none")

    return ceiling
