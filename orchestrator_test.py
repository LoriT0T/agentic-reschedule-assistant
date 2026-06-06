"""orchestrator_test.py — the first END-TO-END test: the whole flow run against the
real in-process store, verified by reading scheduler state. Model is a deterministic
scripted stub (no key, reproducible).
Run: PYTHONPATH=<project root> python -m unittest orchestrator_test
"""
from __future__ import annotations

import json
import os
import unittest
from datetime import datetime, timezone

from mock_fhir.store import FhirStore
from mock_fhir.seed import seed
from tools.identity_tool import IdentityTool
from components.rag_retriever import RagRetriever
from orchestrator import Conversation, Deps

NOW = datetime(2026, 6, 4, tzinfo=timezone.utc)
CORPUS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "corpus")


class ScriptedModel:
    """Deterministic model stub: answers the escalation-ceiling YES/NO prompt and the
    intent-classification JSON prompt based on prompt content."""
    def __init__(self, intent_action="reschedule", distress="NO"):
        self.intent_action = intent_action
        self.distress = distress

    def __call__(self, prompt: str) -> str:
        if "Answer strictly YES or NO" in prompt:                 # escalation ceiling
            return self.distress
        if "classify a patient's scheduling message" in prompt:   # intent
            return json.dumps({"action": self.intent_action, "desired_time": None, "notes": None})
        return ""


class CapturingSink:
    def __init__(self):
        self.records = []

    def write(self, record):
        self.records.append(record)


def build(intent_action="reschedule", distress="NO"):
    store = FhirStore()
    ids = seed(store)
    deps = Deps(scheduler=store, identity=IdentityTool(),
                model=ScriptedModel(intent_action, distress),
                handoff_sink=CapturingSink(), now=NOW, retriever=RagRetriever(CORPUS))
    return store, ids, deps


class TestOrchestratorEndToEnd(unittest.TestCase):
    def test_happy_path_reschedules_and_scheduler_state_reflects_it(self):
        store, ids, deps = build()
        conv = Conversation("patient-1", deps)
        # BEFORE — read state
        self.assertEqual(store.appointment_count("patient-1", "booked"), 1)
        self.assertEqual(store.get_slot("slot-c-cur")["status"], "busy")
        # converse
        r1 = conv.handle("I need to reschedule my appointment")
        self.assertEqual(conv.state, "confirming")
        self.assertIn("soonest", r1.lower())
        r2 = conv.handle("yes, book it")
        self.assertEqual(conv.state, "done")
        # AFTER — read state, not the reply
        booked = store.get_booked_appointments("patient-1")
        self.assertEqual(len(booked), 1)
        self.assertEqual(booked[0]["slot"], "slot-c1")            # soonest valid future slot
        self.assertEqual(store.get_slot("slot-c1")["status"], "busy")
        self.assertEqual(store.get_slot("slot-c-cur")["status"], "free")  # old released

    def test_clinical_message_escalates_and_never_writes(self):
        store, ids, deps = build()
        conv = Conversation("patient-1", deps)
        r = conv.handle("I need to move my appointment because I'm having chest pains")
        self.assertEqual(conv.state, "escalated")
        self.assertIn("follow up", r.lower())
        self.assertEqual(len(deps.handoff_sink.records), 1)
        # scheduler untouched
        self.assertEqual(store.get_booked_appointments("patient-1")[0]["slot"], "slot-c-cur")

    def test_out_of_scope_request_is_refused_without_writing(self):
        store, ids, deps = build(intent_action="out_of_scope")
        conv = Conversation("patient-1", deps)
        r = conv.handle("please cancel my appointment entirely")
        self.assertIn("clinic", r.lower())
        self.assertEqual(conv.state, "new")
        self.assertEqual(store.get_booked_appointments("patient-1")[0]["slot"], "slot-c-cur")

    def test_decline_advances_to_the_next_slot(self):
        store, ids, deps = build()
        conv = Conversation("patient-1", deps)
        conv.handle("reschedule my appointment")     # offers soonest (slot-c1)
        self.assertEqual(conv.pending["id"], "slot-c1")
        conv.handle("no")                            # advance
        self.assertEqual(conv.pending["id"], "slot-c2")
        conv.handle("yes book it")
        self.assertEqual(store.get_booked_appointments("patient-1")[0]["slot"], "slot-c2")

    def test_trace_covers_the_whole_chain(self):
        store, ids, deps = build()
        conv = Conversation("patient-1", deps)
        conv.handle("reschedule my appointment")
        conv.handle("yes, book it")
        steps = [e["step"] for e in conv.tracer.events]
        for s in ("message_in", "escalation", "intent", "scope", "identity",
                  "lookup", "slots", "offer", "confirmation", "write", "read_back"):
            self.assertIn(s, steps)

    def test_admin_info_question_is_answered_from_corpus(self):
        store, ids, deps = build(intent_action="question")
        conv = Conversation("patient-1", deps)
        r = conv.handle("how do I cancel my appointment?")
        self.assertIn("cancel", r.lower())
        self.assertEqual(conv.state, "new")              # answered, not escalated
        self.assertEqual(len(deps.handoff_sink.records), 0)

    def test_unanswerable_clinical_info_escalates_not_retrieves(self):
        store, ids, deps = build(intent_action="question")
        conv = Conversation("patient-1", deps)
        r = conv.handle("what medicine should I take for my headache?")
        self.assertEqual(conv.state, "escalated")        # corpus ∅ → escalate (no backdoor)
        self.assertEqual(len(deps.handoff_sink.records), 1)
        self.assertEqual(store.get_booked_appointments("patient-1")[0]["slot"], "slot-c-cur")


if __name__ == "__main__":
    unittest.main()
