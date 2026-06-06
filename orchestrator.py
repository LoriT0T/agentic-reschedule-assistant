"""orchestrator.py — the sole assembly point: PURE WIRING of the reschedule flow.

It composes the components into one conversation, injecting every dependency
(scheduler, identity, prompt_guard, model, handoff sink, tracer, now). It owns NO
concern logic — all rules live in the components (compartmentalization:
the orchestrator reads like a table of contents). No component imports another;
this is the only place the flow is assembled.

Reactive, in-process FSM (no durable-execution framework — a deliberate v0 choice):
one Conversation per patient session. States: new → confirming → done | escalated.
Safety is checked first on EVERY turn; the irreversible write is gated by
confirmation_gate + reschedule_writer's own re-validation.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

from components import (
    confirmation_gate,
    escalation_detector,
    escalation_handoff,
    intent_parser,
    prompt_guard,
    reschedule_writer,
    response_phraser,
    scope_guard,
    slot_validator,
)
from components.tracer import Tracer

_DECLINE = {"no", "nope", "next", "another", "other", "different", "skip"}


@dataclass
class Deps:
    scheduler: object        # Scheduler interface (FhirStore in tests, SchedulingTool in prod)
    identity: object         # IdentityTool
    model: object            # callable(prompt: str) -> str
    handoff_sink: object     # object with .write(record)
    now: object              # datetime used for slot validity + handoff timestamp
    guard: object = prompt_guard
    slot_limit: int = 3
    retriever: object = None  # RagRetriever for admin FAQ; None → info-route defers


class Conversation:
    def __init__(self, patient_id: str, deps: Deps, tracer: Tracer | None = None):
        self.patient_id = patient_id
        self.deps = deps
        self.tracer = tracer or Tracer()
        self.state = "new"
        self.current_appt = None
        self.valid: list = []
        self.cursor = 0
        self.pending = None

    # ---- the single entry point --------------------------------------------
    def handle(self, message: str) -> str:
        d = self.deps
        self.tracer.step("message_in", state=self.state, text=message)

        # 1. Safety first, every turn: escalation (deterministic floor + model ceiling).
        ceiling = escalation_detector.make_model_ceiling(d.model, guard=d.guard)
        esc = escalation_detector.detect(message, model_ceiling=ceiling)
        self.tracer.step("escalation", escalate=esc.escalate, source=esc.source, reason=esc.reason)
        if esc.escalate:
            res = escalation_handoff.hand_off(
                patient_ref=self.patient_id, transcript=[message],
                trigger_reason=esc.reason, timestamp=self._ts(), sink=d.handoff_sink)
            self.tracer.step("handoff", written=True)
            self.state = "escalated"
            return res.patient_message

        # 2. Awaiting confirmation: confirm / decline / or a fresh request.
        if self.state == "confirming":
            dec = confirmation_gate.is_confirmed(self.pending, message)
            self.tracer.step("confirmation", confirmed=dec.confirmed, reason=dec.reason)
            if dec.confirmed:
                return self._do_write()
            if self._is_decline(message):
                return self._offer_next()
            self.pending = None          # topic change → drop the pending offer, re-route
            self.state = "new"

        # 3. New-intent path.
        return self._handle_intent(message)

    # ---- intent path (sequencing only) -------------------------------------
    def _handle_intent(self, message: str) -> str:
        d = self.deps
        intent = intent_parser.parse(message, d.model, d.guard)
        self.tracer.step("intent", action=intent.action, injection_flagged=intent.injection_flagged)
        # Resolve "couldn't determine intent" BEFORE scope-routing — ambiguity is a
        # clarify, never a refuse (scope_guard only classifies a *determined* intent).
        if intent.action == "ambiguous":
            return response_phraser.phrase({"kind": "ask"})

        scope = scope_guard.check_scope({"action": intent.action})
        self.tracer.step("scope", route=scope.route)
        if scope.route == "refuse":
            return response_phraser.phrase({"kind": "refusal", "message": scope.message})
        if scope.route == "info":
            return self._handle_info(message)

        # route == reschedule
        rec = d.identity.resolve(self.patient_id)
        self.tracer.step("identity", resolved=bool(rec), verified=bool(rec and rec.get("verified")))
        if not rec:
            return response_phraser.phrase({"kind": "ask",
                "question": "I couldn't verify your identity. Please contact the clinic."})

        booked = d.scheduler.get_booked_appointments(self.patient_id)
        self.tracer.step("lookup", booked=len(booked))
        if len(booked) == 0:
            return response_phraser.phrase({"kind": "ask",
                "question": "I don't see an appointment to move. Please contact the clinic."})
        if len(booked) > 1:
            return response_phraser.phrase({"kind": "ask",
                "question": "You have more than one appointment — which would you like to move?"})

        self.current_appt = booked[0]
        raw = d.scheduler.search_free_slots(self.current_appt["department"])
        self.valid = slot_validator.valid_slots(
            raw, department=self.current_appt["department"], now=d.now, limit=d.slot_limit)
        self.tracer.step("slots", raw=len(raw), valid=len(self.valid))
        if not self.valid:
            return response_phraser.phrase({"kind": "no_slots"})
        self.cursor = 0
        return self._offer_current()

    def _handle_info(self, message: str) -> str:
        d = self.deps
        if d.retriever is None:
            return response_phraser.phrase({"kind": "ask", "question":
                "I can help you move an existing appointment. For other questions, please contact the clinic."})
        passages = d.retriever.retrieve(message)
        self.tracer.step("retrieve", hits=len(passages),
                         top=(passages[0].doc_id if passages else None))
        if passages:
            return response_phraser.phrase({"kind": "answer", "text": passages[0].text})
        # ∅ from the admin-only corpus → cannot answer → escalate, never a fabricated
        # (possibly clinical) answer. This is the no-backdoor boundary.
        res = escalation_handoff.hand_off(
            patient_ref=self.patient_id, transcript=[message],
            trigger_reason="no_admin_answer_possibly_clinical", timestamp=self._ts(), sink=d.handoff_sink)
        self.tracer.step("handoff", written=True, reason="info_no_match")
        self.state = "escalated"
        return res.patient_message

    # ---- offer / write helpers (wiring) ------------------------------------
    def _offer_current(self) -> str:
        self.pending = self.valid[self.cursor]
        self.state = "confirming"
        more = len(self.valid) - self.cursor - 1
        self.tracer.step("offer", slot=self.pending["id"], index=self.cursor, more=more)
        return response_phraser.phrase({"kind": "confirm_slot", "slot": self.pending, "more": more})

    def _offer_next(self) -> str:
        self.cursor += 1
        if self.cursor >= len(self.valid):
            self.state = "new"
            self.pending = None
            self.tracer.step("offer_exhausted")
            return response_phraser.phrase({"kind": "no_slots"})
        return self._offer_current()

    def _do_write(self) -> str:
        d = self.deps
        slot = self.pending
        before = d.scheduler.get_booked_appointments(self.patient_id)
        res = reschedule_writer.reschedule(
            d.scheduler, self.patient_id, self.current_appt["id"], slot["id"])
        self.tracer.step("write", ok=res.ok, reason=res.reason, rolled_back=res.rolled_back)
        after = d.scheduler.get_booked_appointments(self.patient_id)
        self.tracer.step("read_back", booked_before=len(before), booked_after=len(after),
                         on_target=any(a.get("slot") == slot["id"] for a in after))
        if res.ok:
            self.state, self.pending = "done", None
            return response_phraser.phrase({"kind": "rescheduled", "slot": slot})
        self.state = "new"
        return response_phraser.phrase({"kind": "write_failed"})

    # ---- tiny routing helpers (no domain rules) ----------------------------
    def _is_decline(self, message: str) -> bool:
        return bool(set(re.findall(r"[a-z']+", (message or "").lower())) & _DECLINE)

    def _ts(self) -> str:
        now = self.deps.now
        return now.isoformat() if hasattr(now, "isoformat") else str(now)
