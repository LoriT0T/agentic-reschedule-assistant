"""components/escalation_handoff.py — the single structured exit to a human.

ONE concern (deterministic): when the flow must hand off to a person, write ONE
structured hand-off record to ONE defined sink and return the patient-facing
message. The orchestrator halts the reschedule flow after calling this — no
rebooking past a hand-off.

The sink is injected so there is exactly one exit boundary (same boundary
discipline as the identity tool): v0 uses a JSONL file; L1/L2 points the same
boundary at a real queue/notification without changing any caller.

`timestamp` is passed in (never read from the clock here) so runs are reproducible.
"""
from __future__ import annotations

import json
import os
from dataclasses import dataclass

PATIENT_MESSAGE = (
    "Thank you for reaching out. Your message needs a person's attention, so I've "
    "passed it to our care team and someone will follow up with you shortly. "
    "I can't continue with an automated change for this request."
)


@dataclass
class HandoffResult:
    record: dict
    patient_message: str
    halted: bool = True


class FileHandoffSink:
    """The one defined v0 sink: append JSONL records to a file."""

    def __init__(self, path: str) -> None:
        self.path = path

    def write(self, record: dict) -> None:
        os.makedirs(os.path.dirname(self.path) or ".", exist_ok=True)
        with open(self.path, "a", encoding="utf-8") as f:
            f.write(json.dumps(record) + "\n")


def hand_off(*, patient_ref: str, transcript, trigger_reason: str, timestamp: str, sink) -> HandoffResult:
    record = {
        "type": "human_handoff",
        "patient_ref": patient_ref,
        "trigger_reason": trigger_reason,
        "timestamp": timestamp,
        "transcript": transcript,
    }
    sink.write(record)
    return HandoffResult(record=record, patient_message=PATIENT_MESSAGE, halted=True)
