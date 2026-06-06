"""demo.py — run ONE reschedule end-to-end and print the full trace + scheduler state.

Deterministic scripted model (no API key). Shows the whole chain executing once:
intent → escalation → identity → lookup → slot_validator → offer → confirmation_gate
→ reschedule_writer (re-validate + write) → scheduler read-back → confirm.
Run: cd <project root> && PYTHONPATH=. python3 demo.py
"""
from __future__ import annotations

import json
from datetime import datetime, timezone

from mock_fhir.store import FhirStore
from mock_fhir.seed import seed
from tools.identity_tool import IdentityTool
from orchestrator import Conversation, Deps


class ScriptedModel:
    def __call__(self, prompt: str) -> str:
        if "Answer strictly YES or NO" in prompt:
            return "NO"
        if "classify a patient's scheduling message" in prompt:
            return json.dumps({"action": "reschedule", "desired_time": None, "notes": None})
        return ""


class Sink:
    def __init__(self):
        self.records = []

    def write(self, r):
        self.records.append(r)


def state(store, pid):
    booked = store.get_booked_appointments(pid)
    return (f"booked={len(booked)} on {[a['slot'] for a in booked]}  |  "
            f"slot-c-cur={store.get_slot('slot-c-cur')['status']}, "
            f"slot-c1={store.get_slot('slot-c1')['status']}")


def main():
    store = FhirStore()
    seed(store)
    deps = Deps(scheduler=store, identity=IdentityTool(), model=ScriptedModel(),
                handoff_sink=Sink(), now=datetime(2026, 6, 4, tzinfo=timezone.utc))
    conv = Conversation("patient-1", deps)

    print("BEFORE:", state(store, "patient-1"), "\n")
    for msg in ["I need to reschedule my appointment", "yes, book it"]:
        reply = conv.handle(msg)
        print(f"PATIENT: {msg}")
        print(f"ASSISTANT: {reply}\n")
    print("TRACE:")
    print(conv.tracer.render(), "\n")
    print("AFTER :", state(store, "patient-1"))
    conv.tracer.save("runtime/trace/demo.json")
    print("\n(trace saved to runtime/trace/demo.json)")


if __name__ == "__main__":
    main()
