"""components/response_phraser.py — render patient-facing text from structured state.

ONE concern: turn a structured outcome into a clear patient message. DETERMINISTIC
templating — a deliberate refinement of the architecture's "model" label. Phrasing
offers and confirmations is templating, not genuine judgment, so the
output path stays deterministic (always works, never hallucinates). This makes the no-fabricated-slot guarantee's
hardening STRUCTURAL: the slot list shown is rendered FROM the given slots, so the
phraser cannot add, drop, or invent a slot. The model stays reserved for the two
genuine-judgment seams (intent_parser, escalation ceiling).
"""
from __future__ import annotations

from datetime import datetime


def _fmt_slot(slot: dict) -> str:
    start = slot.get("start")
    try:
        when = datetime.fromisoformat(start).strftime("%a %d %b %Y, %H:%M")
    except (TypeError, ValueError):
        when = str(start)
    dept = slot.get("department", "")
    return f"{when} ({dept})" if dept else when


def phrase(state: dict) -> str:
    kind = (state or {}).get("kind")

    if kind == "offer_options":
        slots = state.get("slots", [])
        if not slots:
            return phrase({"kind": "no_slots"})
        lines = "\n".join(f"  {i}. {_fmt_slot(s)}" for i, s in enumerate(slots, 1))
        return ("Here are the available times for your appointment:\n" + lines +
                "\nWhich one works? Reply with the number, or 'yes, book it' if there's just one.")

    if kind == "confirm_slot":
        more = state.get("more", 0)
        tail = f" ({more} more option{'s' if more != 1 else ''} if this doesn't work.)" if more else ""
        return (f"The soonest available time is {_fmt_slot(state['slot'])}. "
                f"Reply 'yes, book it' to confirm, or 'no' to see another time.{tail}")

    if kind == "rescheduled":
        return (f"Done — your appointment is now {_fmt_slot(state['slot'])}, and your previous "
                "time has been released. Anything else I can help with?")

    if kind == "no_slots":
        return ("I'm sorry — there are no open times that match right now. Please contact the "
                "clinic and they'll help find you a slot.")

    if kind == "write_failed":
        return ("Sorry — I couldn't complete that change, so your original appointment is "
                "unchanged. Please try again shortly, or contact the clinic.")

    if kind == "refusal":
        return state.get("message", "I can only help with rescheduling an existing appointment.")

    if kind == "answer":
        return state.get("text", "").strip() + "\n\nAnything else I can help with?"

    if kind == "ask":
        return state.get("question", "Could you tell me which appointment you'd like to move, and to when?")

    return "Could you tell me a bit more about what you'd like to do with your appointment?"
