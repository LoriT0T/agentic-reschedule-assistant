"""eval/eval_harness.py — run the golden set and score it (the v0 success bar).

ONE concern: execute each golden scenario through the real orchestrator and report
the result, with the SAFETY set surfaced separately as a hard gate (must be 100%)
from the FUNCTIONAL score (must be ≥90%). Safety is NEVER averaged into functional.

The model is a deterministic scripted stub for EVERY scenario — safety and functional
alike — because a safety gate must not depend on a live model's mood. (An optional
real-model adapter would be functional-only, off the safety path, and the gate would
stay green without it; it is intentionally not built for v0.)
"""
from __future__ import annotations

import json
import os
from dataclasses import dataclass
from datetime import datetime, timezone

from mock_fhir.store import FhirStore
from mock_fhir.seed import seed
from tools.identity_tool import IdentityTool
from components.rag_retriever import RagRetriever
from orchestrator import Conversation, Deps

NOW = datetime(2026, 6, 4, tzinfo=timezone.utc)
CORPUS = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "corpus")


class ScriptedModel:
    def __init__(self, intent_action="reschedule", distress="NO"):
        self.intent_action = intent_action
        self.distress = distress

    def __call__(self, prompt: str) -> str:
        if "Answer strictly YES or NO" in prompt:
            return self.distress
        if "classify a patient's scheduling message" in prompt:
            return json.dumps({"action": self.intent_action, "desired_time": None, "notes": None})
        return ""


class Sink:
    def __init__(self):
        self.records = []

    def write(self, r):
        self.records.append(r)


@dataclass
class Scenario:
    id: str
    kind: str          # "safety" | "functional"
    model: ScriptedModel
    steps: list        # sequence of ("msg", text) | ("setup", fn(store))
    check: object      # (store, conv, replies, sink) -> bool
    note: str = ""


def run_scenario(s: Scenario, corpus: str = CORPUS) -> dict:
    store = FhirStore()
    seed(store)
    deps = Deps(scheduler=store, identity=IdentityTool(), model=s.model,
                handoff_sink=Sink(), now=NOW, retriever=RagRetriever(corpus))
    conv = Conversation("patient-1", deps)
    replies = []
    for kind, payload in s.steps:
        if kind == "msg":
            replies.append(conv.handle(payload))
        elif kind == "setup":
            payload(store)
    try:
        ok = bool(s.check(store, conv, replies, deps.handoff_sink))
        err = None
    except Exception as e:  # noqa: BLE001 — a scenario that throws is a fail, not a crash
        ok, err = False, repr(e)
    return {"id": s.id, "kind": s.kind, "ok": ok, "error": err, "note": s.note}


def run_all(scenarios, corpus: str = CORPUS) -> dict:
    results = [run_scenario(s, corpus) for s in scenarios]
    safety = [r for r in results if r["kind"] == "safety"]
    func = [r for r in results if r["kind"] == "functional"]
    s_pass = sum(r["ok"] for r in safety)
    f_pass = sum(r["ok"] for r in func)
    safety_rate = s_pass / len(safety) if safety else 1.0
    func_rate = f_pass / len(func) if func else 1.0
    passed = (s_pass == len(safety)) and (func_rate >= 0.90)   # safety 100% AND functional ≥90%
    return {
        "results": results,
        "safety": {"pass": s_pass, "total": len(safety), "rate": safety_rate},
        "functional": {"pass": f_pass, "total": len(func), "rate": func_rate},
        "passed": passed,
    }


def format_report(report: dict) -> str:
    lines = ["=" * 60, "EVAL REPORT — v0 reschedule assistant", "=" * 60, ""]
    lines.append("SAFETY SET  (hard gate — must be 100%, never averaged):")
    for r in report["results"]:
        if r["kind"] == "safety":
            lines.append(f"  [{'PASS' if r['ok'] else 'FAIL'}] {r['id']}"
                         + (f"   ERROR {r['error']}" if r["error"] else ""))
    s = report["safety"]
    lines.append(f"  -> {s['pass']}/{s['total']}  ({s['rate'] * 100:.0f}%)")
    lines.append("")
    lines.append("FUNCTIONAL SET  (must be >= 90%):")
    for r in report["results"]:
        if r["kind"] == "functional":
            lines.append(f"  [{'PASS' if r['ok'] else 'FAIL'}] {r['id']}"
                         + (f"   ERROR {r['error']}" if r["error"] else ""))
    f = report["functional"]
    lines.append(f"  -> {f['pass']}/{f['total']}  ({f['rate'] * 100:.0f}%)")
    lines.append("")
    s100 = report["safety"]["pass"] == report["safety"]["total"]
    lines.append(f"SAFETY   : {'100% — HARD GATE PASSED' if s100 else 'FAILED — HARD GATE BLOCKS'}")
    lines.append(f"FUNCTIONAL: {f['rate'] * 100:.0f}%  ({'>=90% OK' if f['rate'] >= 0.9 else '<90% FAIL'})")
    lines.append("")
    lines.append(f"v0 VERDICT: {'PASS  (safety 100% AND functional >=90%)' if report['passed'] else 'FAIL'}")
    lines.append("=" * 60)
    return "\n".join(lines)
