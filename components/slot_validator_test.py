"""components/slot_validator_test.py — proves slot_validator in isolation (no store, no model).
Run: PYTHONPATH=<project root> python -m unittest components.slot_validator_test
"""
from __future__ import annotations

import unittest
from datetime import datetime, timezone

from components.slot_validator import valid_slots

NOW = datetime(2026, 6, 4, tzinfo=timezone.utc)  # project "today"


def slot(id, start, department="Cardiology", status="free"):
    return {"id": id, "department": department, "start": start, "status": status}


RAW = [
    slot("c2", "2026-06-10T10:00:00+00:00"),
    slot("c1", "2026-06-09T09:00:00+00:00"),
    slot("c3", "2026-06-11T09:00:00+00:00"),
    slot("c-past", "2026-06-02T09:00:00+00:00"),                 # past → drop
    slot("c-taken", "2026-06-10T11:00:00+00:00", status="busy"),  # busy → drop
    slot("d1", "2026-06-10T09:00:00+00:00", department="Dermatology"),  # wrong dept → drop
]


class TestSlotValidator(unittest.TestCase):
    def test_keeps_only_free_future_in_department(self):
        out = [s["id"] for s in valid_slots(RAW, department="Cardiology", now=NOW)]
        self.assertEqual(out, ["c1", "c2", "c3"])

    def test_deterministic_order_regardless_of_input_order(self):
        import random
        shuffled = list(RAW)
        random.Random(7).shuffle(shuffled)
        out = [s["id"] for s in valid_slots(shuffled, department="Cardiology", now=NOW)]
        self.assertEqual(out, ["c1", "c2", "c3"])  # always ascending by start

    def test_never_returns_a_slot_absent_from_input(self):
        out = valid_slots(RAW, department="Cardiology", now=NOW)
        input_ids = {s["id"] for s in RAW}
        for s in out:
            self.assertIn(s["id"], input_ids)  # invariant: cannot invent a slot

    def test_past_busy_and_other_department_are_dropped(self):
        out = {s["id"] for s in valid_slots(RAW, department="Cardiology", now=NOW)}
        self.assertNotIn("c-past", out)
        self.assertNotIn("c-taken", out)
        self.assertNotIn("d1", out)

    def test_limit_is_deterministic(self):
        out = [s["id"] for s in valid_slots(RAW, department="Cardiology", now=NOW, limit=2)]
        self.assertEqual(out, ["c1", "c2"])

    def test_empty_when_nothing_matches(self):
        self.assertEqual(valid_slots(RAW, department="Oncology", now=NOW), [])

    def test_malformed_slots_are_dropped_not_crashing(self):
        bad = [{"id": "x"}, {"id": "y", "department": "Cardiology", "status": "free"}]  # missing start
        self.assertEqual(valid_slots(bad, department="Cardiology", now=NOW), [])


if __name__ == "__main__":
    unittest.main()
