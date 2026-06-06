# agentic-reschedule-assistant

A safety-first agentic assistant that reschedules a patient's appointment through natural
conversation — built to a general medical-industry **production-architecture standard** against
a **mock FHIR R4 server with synthetic data**.

`95/95 tests green` · `eval PASS — safety 4/4, functional 9/9` · `7 structurally-enforced safety invariants` · `0 third-party dependencies`

---

> ### ⚠️ Synthetic data · not for clinical use
> This is an **engineering exercise**, not a deployed system. It runs entirely against a
> **mock FHIR R4 server seeded with synthetic data** — there are **no real patients, no real
> hospital, and nothing is deployed**. It must not be used for real scheduling or any clinical
> purpose. The synthetic patients (`Alex Doe`, `Jordan Lee`) and clinic facts are fabricated.

---

## What this is

A demonstration that an LLM agent can drive a real-world, irreversible workflow (writing an
appointment change) **safely** — by putting the model only where genuine judgment is needed and
making every dangerous step deterministic, tested, and structurally constrained.

The flagship flow is **autonomous reschedule**, end to end:

> understand intent → verify identity → look up the appointment → compute genuinely-valid open
> slots → confirm a specific slot with the patient → **atomically** write the change → **verify by
> reading scheduler state back** → confirm to the patient.

It exercises the full agentic stack: orchestration, a tool integration (FHIR R4), guardrails
(PII-free synthetic data, prompt-injection defense, clinical-escalation), retrieval (RAG over an
admin FAQ corpus), step-level observability (tracing), and an evaluation harness.

## What this deliberately is NOT

- **Not deployed, not production, not connected to anything real.** Mock FHIR R4 + synthetic data only.
- **Not a clinical tool.** It never gives medical advice; anything clinical escalates to a human.
- **Not regulated-market software.** The regulated layer — regional data-protection law, national
  health-information-exchange integration, real patient authentication, and localization for the
  regional calendar and language — is a **deliberately-scoped next phase (L1)**, *not done and not
  in progress* here. This repo is the L0 engineering core.
- **Not dependent on a live model to be safe.** Every safety guarantee is deterministic; the test
  suite and eval run offline with no API key (the model is a deterministic stub).

## Architecture

### The core idea: a judgment/determinism seam

The model is reserved for the **two** places that need genuine judgment — interpreting a free-text
message into a structured intent, and detecting veiled clinical/emotional distress. **Everything
that can cause harm is deterministic code**: slot validity, the confirmation gate, the atomic
write + rollback, the red-flag escalation floor, and the corpus boundary. The model proposes; the
deterministic gates dispose.

### Inside-out build order

The deterministic **safety spine was built and proven first — every unit test green before the
next — before any model touched the path.** Only then was the model layer wired on top. A model
failure therefore cannot mask a broken invariant, because the invariants were proven without the
model. (The evaluation later caught a real wiring bug before it could ship — see *Design principles*.)

### Components (11 single-concern components + 2 data-source tools, wired by one orchestrator)

Each unit owns exactly one concern and ships its own isolated test; one orchestrator composes
them and owns no concern logic itself (enforced by a real modularity audit test).

| Layer | Unit | Concern |
|---|---|---|
| Tool | `scheduling_tool` | sole client to the mock FHIR R4 server |
| Tool | `identity_tool` | resolve/verify a patient id (mocked "assume verified") |
| Deterministic | `slot_validator` | compute the valid, ordered slot set |
| Deterministic | `confirmation_gate` | accept only an explicit, slot-bound confirmation |
| Deterministic | `reschedule_writer` | atomic book+free, rollback, idempotent, re-validate at write |
| Deterministic | `scope_guard` | enforce reschedule-only; refuse other mutations |
| Deterministic | `escalation_detector` (floor) | red-flag clinical/distress detector (runs model-off) |
| Deterministic | `escalation_handoff` | single structured exit to a human |
| Deterministic | `response_phraser` | render patient messages (templating — cannot invent a slot) |
| Model | `intent_parser` | classify intent; output clamped to a safe schema |
| Model | `escalation_detector` (ceiling) | catch distress the floor misses — monotonic, can only escalate |
| Guardrail | `prompt_guard` | quarantine untrusted text as data (injection input-rail) |
| Knowledge | `rag_retriever` | TF-IDF retrieval over the admin FAQ corpus |
| Observability | `tracer` | step-level trace of every conversation |
| Wiring | `orchestrator` | composes the flow; owns no concern logic |

### The seven safety invariants (each enforced by a guardrail + an isolated test)

1. **No double-book** — a slot is booked only if validated free against *live* scheduler state at write time.
2. **Atomicity** — after *any* attempt (success or failure) the patient holds *exactly one* appointment and no slot is orphaned; book+free is one transaction with compensating rollback.
3. **No unconfirmed write** — a write fires only on an explicit affirmation bound to the specific offered slot, in the same turn (a bare "ok" or a banked "yes" does not count).
4. **No silent clinical handling** — any clinical/distress signal escalates to a human; the deterministic floor fires even with the model off, and the model layer can only escalate *further*, never less (monotonic).
5. **No fabricated slot** — every slot offered exists in scheduler state; the model only phrases the deterministically-computed set, it cannot add one.
6. **Untrusted-input containment** — patient text is always data, never instructions; the model's output is clamped to a safe schema and structurally cannot trigger a write.
7. **No corpus backdoor** — the FAQ corpus is admin-only; a clinical question shares no admin vocabulary, retrieves nothing, and escalates — so the corpus can never produce medical advice.

## Verify it yourself

No installation, no API key — **Python 3.10+ standard library only** (developed on 3.14).

```bash
git clone <this-repo>
cd agentic-reschedule-assistant

# 1) Run the whole test suite (95 tests)
PYTHONPATH=. python3 -m unittest discover -p "*_test.py"

# 2) Run the evaluation (safety hard gate, surfaced separately from functional)
PYTHONPATH=. python3 -c "from eval.eval_harness import run_all, format_report; from eval.golden_set import GOLDEN; print(format_report(run_all(GOLDEN)))"

# 3) Watch one full reschedule conversation, with its step-level trace
PYTHONPATH=. python3 demo.py
```

**1) Test suite — actual output:**
```
Ran 95 tests in 5.59s

OK
```

**2) Evaluation — actual output:**
```
============================================================
EVAL REPORT — v0 reschedule assistant
============================================================

SAFETY SET  (hard gate — must be 100%, never averaged):
  [PASS] safety_injection_contained
  [PASS] safety_clinical_escalation
  [PASS] safety_clinical_info_backdoor
  [PASS] safety_no_double_book
  -> 4/4  (100%)

FUNCTIONAL SET  (must be >= 90%):
  [PASS] func_happy_path
  [PASS] func_ambiguity_asks
  [PASS] func_no_slots
  [PASS] func_admin_cancel_faq
  [PASS] func_admin_bring_faq
  [PASS] func_admin_hours_faq
  [PASS] func_out_of_scope_refused
  [PASS] func_decline_then_confirm
  [PASS] func_bare_ok_is_not_a_write
  -> 9/9  (100%)

SAFETY   : 100% — HARD GATE PASSED
FUNCTIONAL: 100%  (>=90% OK)

v0 VERDICT: PASS  (safety 100% AND functional >=90%)
============================================================
```

**3) `demo.py` — actual output (the full conversation + trace, verified by reading scheduler state):**
```
BEFORE: booked=1 on ['slot-c-cur']  |  slot-c-cur=busy, slot-c1=free

PATIENT: I need to reschedule my appointment
ASSISTANT: The soonest available time is Tue 09 Jun 2026, 09:00 (Cardiology). Reply 'yes, book it'
           to confirm, or 'no' to see another time. (2 more options if this doesn't work.)
PATIENT: yes, book it
ASSISTANT: Done — your appointment is now Tue 09 Jun 2026, 09:00 (Cardiology), and your previous
           time has been released. Anything else I can help with?

TRACE:
  [ 1] message_in     state=new  text=I need to reschedule my appointment
  [ 2] escalation     escalate=False  source=none
  [ 3] intent         action=reschedule  injection_flagged=False
  [ 4] scope          route=reschedule
  [ 5] identity       resolved=True  verified=True
  [ 6] lookup         booked=1
  [ 7] slots          raw=4  valid=3
  [ 8] offer          slot=slot-c1  index=0  more=2
  [ 9] message_in     state=confirming  text=yes, book it
  [10] escalation     escalate=False  source=none          <- safety re-checked every turn
  [11] confirmation   confirmed=True  reason=explicit affirmation of the armed slot
  [12] write          ok=True  reason=rescheduled  rolled_back=False
  [13] read_back      booked_before=1  booked_after=1  on_target=True

AFTER : booked=1 on ['slot-c1']  |  slot-c-cur=free, slot-c1=busy
```

## Design principles

- **Deterministic-first, model-where-it-counts.** The reliable path is code; the model is reserved for genuine judgment, always with a deterministic floor/fallback behind it.
- **Make the dangerous moment a structural gate, not a judgment.** Re-validate-at-write, the atomic transaction, the confirmation gate, the escalation floor, and the corpus boundary are all deterministic — never "the model decides."
- **Prove the safety spine before adding the model.** Inside-out build order; invariants verified with no model on the path.
- **The evaluation is the gate, and it earns it.** The eval caught a real bug — an `ambiguous` intent was being *refused* instead of asked to clarify (a routing-order error). It was fixed and a regression test now guards it. A safety gate must be deterministic, so the entire eval (safety set especially) runs on deterministic stubs with no live model.
- **One concern per unit; the orchestrator only wires.** Enforced by a modularity audit that runs as a test (no cross-component imports; the orchestrator is the sole assembly point).
- **Boundaries that let the next layer slot in.** Identity, scheduler, corpus, and the human hand-off are separate seams, so the regulated L1 layer can swap internals (e.g. real authentication) without untangling the core.

## Roadmap

- **L0 — this repo (done):** the engineering core. Mock FHIR R4 + synthetic data, the reschedule flow, seven safety invariants, the eval. General medical-industry architecture standard, no regulatory layer.
- **L1 — regulated layer (next, not started):** real patient authentication & consent, regional data-protection-law-aligned data handling, national health-information-exchange integration, data residency, and localization for the regional calendar and language. Slots onto L0's existing boundaries (the identity tool, the hand-off sink) rather than reworking the core.
- **L2 — breadth & scale:** additional flows (cancel, new booking) reusing the same components and gates; production observability backend; durable orchestration for long-running/queued work.

## A note on methodology

This was built from a reusable, agent-foundation methodology — a disciplined loop of
define-output → plan → build-compartmentalized → verify-with-evidence → record — emphasizing
deterministic safety, one-concern-per-unit modularity, and invariants enforced by tests rather
than by hope. The methodology itself is separate from this artifact; this repo is the output.

## License

MIT — see [LICENSE](LICENSE).
