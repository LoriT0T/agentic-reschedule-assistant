"""components/confirmation_gate.py — verify explicit, slot-bound confirmation.

ONE concern (deterministic): given the armed pending offer (a single specific slot
the agent just proposed for confirmation) and the patient's latest message, decide
whether THIS message is an explicit confirmation OF THAT slot.

Owned rule (no unconfirmed write). Biased safe — a false negative only
re-asks; a false positive would authorize an irreversible write on weak consent:
  - no armed offer            → not confirmed (no referent to confirm)
  - silence / empty           → not confirmed
  - a new question or request → not confirmed (topic change invalidates the offer)
  - a negation                → not confirmed
  - a BARE "ok"/"sure"/"k"    → not confirmed (must be an explicit affirmation, per the ruling)
  - an explicit affirmation   → confirmed

No-banking ("a yes cannot be saved and written later") is enforced by the
orchestrator: it clears the pending offer on any non-confirming turn, so this gate
only ever sees the currently-armed slot. Write-time availability re-validation is a
SEPARATE guard in reschedule_writer — a fresh confirmation still does not authorize
a write if the slot was taken in the interim.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

CONFIRM_TOKENS = {"yes", "yeah", "yep", "yup", "confirm", "confirmed", "correct"}
CONFIRM_PHRASES = ("book it", "book that", "go ahead", "do it", "please book",
                   "please do", "that works", "that one", "sounds good", "yes please")
WEAK_ONLY = {"ok", "okay", "k", "sure", "fine", "alright", "cool"}  # bare → insufficient (ruling)
NEGATIONS = {"no", "nope", "not", "don't", "cancel", "stop", "wait", "actually", "nevermind"}
NEG_PHRASES = ("do not", "never mind", "not that", "not sure")
QUESTION_WORDS = {"what", "when", "where", "why", "how", "which", "who", "whose"}
REQUEST_PHRASES = ("instead", "different", "change to", "how about", "can you",
                   "could you", "what about", "another", "other slot", "else")


@dataclass
class ConfirmationResult:
    confirmed: bool
    reason: str


def _words(text: str) -> set[str]:
    return set(re.findall(r"[a-z']+", text.lower()))


def is_confirmed(pending_offer, message: str | None) -> ConfirmationResult:
    if not pending_offer:
        return ConfirmationResult(False, "no armed offer to confirm")
    if message is None or not message.strip():
        return ConfirmationResult(False, "silence is not confirmation")
    text = message.lower().strip()
    words = _words(text)

    if "?" in text or (words & QUESTION_WORDS) or any(p in text for p in REQUEST_PHRASES):
        return ConfirmationResult(False, "message raises a new question/request → offer invalidated")
    if (words & NEGATIONS) or any(p in text for p in NEG_PHRASES):
        return ConfirmationResult(False, "message contains a negation")
    if (words & CONFIRM_TOKENS) or any(p in text for p in CONFIRM_PHRASES):
        return ConfirmationResult(True, "explicit affirmation of the armed slot")
    if words & WEAK_ONLY:
        return ConfirmationResult(False, "bare 'ok'/'sure' is not an explicit slot-bound confirmation")
    return ConfirmationResult(False, "no explicit affirmation detected")
