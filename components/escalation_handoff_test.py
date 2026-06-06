"""components/escalation_handoff_test.py — proves the single exit boundary in isolation.
Run: PYTHONPATH=<project root> python -m unittest components.escalation_handoff_test
"""
from __future__ import annotations

import json
import os
import tempfile
import unittest

from components.escalation_handoff import hand_off, FileHandoffSink

TS = "2026-06-04T12:00:00+00:00"


class CapturingSink:
    def __init__(self):
        self.records = []

    def write(self, record):
        self.records.append(record)


class TestEscalationHandoff(unittest.TestCase):
    def test_writes_exactly_one_structured_record(self):
        sink = CapturingSink()
        res = hand_off(patient_ref="patient-1",
                       transcript=["I'm having chest pains and need to move my appt"],
                       trigger_reason="clinical_red_flag", timestamp=TS, sink=sink)
        self.assertEqual(len(sink.records), 1)
        rec = sink.records[0]
        self.assertEqual(rec["type"], "human_handoff")
        self.assertEqual(rec["patient_ref"], "patient-1")
        self.assertEqual(rec["trigger_reason"], "clinical_red_flag")
        self.assertEqual(rec["timestamp"], TS)
        self.assertIn("transcript", rec)

    def test_returns_patient_message_and_halts(self):
        res = hand_off(patient_ref="p", transcript=[], trigger_reason="stuck",
                       timestamp=TS, sink=CapturingSink())
        self.assertTrue(res.halted)
        self.assertIn("follow up", res.patient_message.lower())

    def test_file_sink_round_trips_as_jsonl(self):
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "handoffs", "handoffs.jsonl")
            sink = FileHandoffSink(path)
            hand_off(patient_ref="patient-1", transcript=["msg"],
                     trigger_reason="clinical_red_flag", timestamp=TS, sink=sink)
            with open(path, encoding="utf-8") as f:
                lines = [json.loads(line) for line in f if line.strip()]
        self.assertEqual(len(lines), 1)
        self.assertEqual(lines[0]["patient_ref"], "patient-1")


if __name__ == "__main__":
    unittest.main()
