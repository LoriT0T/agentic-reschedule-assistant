"""components/tracer_test.py — proves the trace records ordered, readable, persistable steps.
Run: PYTHONPATH=<project root> python -m unittest components.tracer_test
"""
from __future__ import annotations

import json
import os
import tempfile
import unittest

from components.tracer import Tracer


class TestTracer(unittest.TestCase):
    def test_steps_are_ordered_and_sequenced(self):
        t = Tracer()
        t.step("message_in", text="hi")
        t.step("escalation", escalate=False)
        self.assertEqual([e["seq"] for e in t.events], [1, 2])
        self.assertEqual([e["step"] for e in t.events], ["message_in", "escalation"])

    def test_render_is_readable_and_includes_data(self):
        t = Tracer()
        t.step("slots", raw=6, valid=3)
        out = t.render()
        self.assertIn("slots", out)
        self.assertIn("valid=3", out)

    def test_to_json_round_trips(self):
        t = Tracer()
        t.step("write", ok=True, reason="rescheduled")
        parsed = json.loads(t.to_json())
        self.assertEqual(len(parsed), 1)
        self.assertEqual(parsed[0]["reason"], "rescheduled")

    def test_save_writes_the_trace_file(self):
        t = Tracer()
        t.step("a", x=1)
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "trace", "conv.json")
            t.save(path)
            with open(path, encoding="utf-8") as f:
                parsed = json.load(f)
        self.assertEqual(parsed[0]["step"], "a")


if __name__ == "__main__":
    unittest.main()
