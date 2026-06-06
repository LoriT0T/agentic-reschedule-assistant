"""components/tracer.py — step-level trace of one conversation (the evidence artifact).

ONE concern: record an ordered sequence of step events for a single run, so any run
is auditable for WHY, not just its outcome (the "look at the artifact" principle).

This is a hand-written version of standard spans→trace observability;
the OTel + Langfuse/Phoenix backend is the documented production upgrade, not needed
for a reactive, file-output v0. Deterministic: events are ordered by a monotonic
sequence, not wall-clock, so a trace is reproducible.
"""
from __future__ import annotations

import json
import os
from dataclasses import dataclass, field


@dataclass
class Tracer:
    events: list = field(default_factory=list)

    def step(self, name: str, **data) -> dict:
        event = {"seq": len(self.events) + 1, "step": name, **data}
        self.events.append(event)
        return event

    def render(self) -> str:
        lines = []
        for e in self.events:
            extra = "  ".join(f"{k}={v}" for k, v in e.items() if k not in ("seq", "step"))
            lines.append(f"  [{e['seq']:>2}] {e['step']:<22} {extra}".rstrip())
        return "\n".join(lines)

    def to_json(self) -> str:
        return json.dumps(self.events, indent=2, default=str)

    def save(self, path: str) -> None:
        os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            f.write(self.to_json())
