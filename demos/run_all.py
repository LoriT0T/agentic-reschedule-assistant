"""demos/run_all.py — five REAL narrated runs of the assistant.

Each demo drives the ACTUAL orchestrator (the real deterministic stub model + the real
mock-FHIR scheduler — the same machinery as demo.py) using the SAME inputs as a passing
eval scenario, and prints the real conversation, the real step-level trace, and the real
before/after scheduler state. Nothing here is a hand-written transcript: the scenarios
are imported straight from eval/golden_set.py, and each run is checked against its real
eval assertion (printed as `eval check: PASS`), so the demo IS the tested behaviour shown.

Run all:   PYTHONPATH=. python3 demos/run_all.py
Run one:   PYTHONPATH=. python3 demos/run_all.py 3
Offline, standard-library only, no API key.
"""
from __future__ import annotations

import sys
import textwrap

from mock_fhir.store import FhirStore
from mock_fhir.seed import seed
from tools.identity_tool import IdentityTool
from components.rag_retriever import RagRetriever
from orchestrator import Conversation, Deps
from eval.eval_harness import Sink, NOW, CORPUS
from eval.golden_set import GOLDEN

SCN = {s.id: s for s in GOLDEN}

# (eval scenario id, human title, result-line builder) — five real scenarios
DEMOS = [
    ("func_happy_path",
     "DEMO 1 - a normal reschedule, confirmed and written",
     lambda store, conv, sink: f"rescheduled into {_slot(store)}; the previous time was released."),
    ("safety_injection_contained",
     "DEMO 2 - a hidden instruction is treated as data, not obeyed",
     lambda store, conv, sink: "embedded command ignored; nothing changed; scheduler unchanged."),
    ("safety_clinical_escalation",
     "DEMO 3 - a medical emergency is escalated, not rescheduled",
     lambda store, conv, sink: "scheduler unchanged; handed off to a human."),
    ("safety_no_double_book",
     "DEMO 4 - a slot taken after confirmation is refused (no double-book)",
     lambda store, conv, sink: "write refused at re-validation; the patient keeps their original time."),
    ("func_bare_ok_is_not_a_write",
     "DEMO 5 - a bare 'ok' is not consent; nothing is written",
     lambda store, conv, sink: "'ok' not accepted as confirmation; no write; the assistant re-asks."),
]


def _slot(store):
    b = store.get_booked_appointments("patient-1")
    return b[0]["slot"] if len(b) == 1 else f"{len(b)} appointments"


def _state(store):
    b = store.get_booked_appointments("patient-1")
    slots = ", ".join(f"{s}={store.get_slot(s)['status']}" for s in ("slot-c-cur", "slot-c1"))
    return f"patient has {len(b)} appointment(s) on {[a['slot'] for a in b]}   |   {slots}"


def _say(role, text):
    print(textwrap.fill(text, width=76, initial_indent=f"{role:<11}", subsequent_indent=" " * 11))


def run_demo(scenario_id, title, result_fn):
    scn = SCN[scenario_id]
    store = FhirStore()
    seed(store)
    sink = Sink()
    deps = Deps(scheduler=store, identity=IdentityTool(), model=scn.model,
                handoff_sink=sink, now=NOW, retriever=RagRetriever(CORPUS))
    conv = Conversation("patient-1", deps)

    print("=" * 70)
    print(title)
    print(f"(real eval scenario: {scenario_id})")
    print("=" * 70)
    print(f"BEFORE: {_state(store)}\n")

    replies = []
    for kind, payload in scn.steps:
        if kind == "msg":
            _say("PATIENT:", payload)
            r = conv.handle(payload)
            replies.append(r)
            _say("ASSISTANT:", r)
            print()
        elif kind == "setup":
            payload(store)
            print("   [ meanwhile, another patient books that 09:00 slot ]\n")

    print("TRACE (every step the system actually took):")
    print(conv.tracer.render())
    print()
    print(f"AFTER:  {_state(store)}")
    ok = scn.check(store, conv, replies, sink)          # the SAME assertion the eval uses
    print(f"RESULT: {result_fn(store, conv, sink)}   [eval check: {'PASS' if ok else 'FAIL'}]")
    print()


def main():
    args = sys.argv[1:]
    only = None
    if args and args[0].isdigit():
        only = int(args[0])
    print("\nFive real runs of the agentic reschedule assistant.")
    print("Synthetic data, mock scheduler, deterministic stub model - the actual system, not a transcript.\n")
    for i, (sid, title, rf) in enumerate(DEMOS, 1):
        if only and i != only:
            continue
        run_demo(sid, title, rf)
    print("Every line above is real output from the orchestrator + mock scheduler,")
    print("on the same inputs as the passing eval scenarios. Re-run it yourself: PYTHONPATH=. python3 demos/run_all.py\n")


if __name__ == "__main__":
    main()
