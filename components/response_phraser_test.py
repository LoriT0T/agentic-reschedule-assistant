"""components/response_phraser_test.py — proves phrasing is deterministic and cannot
add a slot beyond the given set (the no-fabrication guarantee).
Run: PYTHONPATH=<project root> python -m unittest components.response_phraser_test
"""
from __future__ import annotations

import unittest

from components.response_phraser import phrase

SLOTS = [
    {"id": "c1", "start": "2026-06-09T09:00:00+00:00", "department": "Cardiology"},
    {"id": "c2", "start": "2026-06-10T10:00:00+00:00", "department": "Cardiology"},
]


class TestResponsePhraser(unittest.TestCase):
    def test_offer_lists_exactly_the_given_slots(self):
        out = phrase({"kind": "offer_options", "slots": SLOTS})
        self.assertIn("09:00", out)
        self.assertIn("10:00", out)
        # exactly two enumerated options — no invented third slot
        self.assertIn("1.", out)
        self.assertIn("2.", out)
        self.assertNotIn("3.", out)

    def test_offer_cannot_contain_a_slot_absent_from_input(self):
        out = phrase({"kind": "offer_options", "slots": SLOTS})
        self.assertNotIn("11:00", out)   # a time not in the given set never appears
        self.assertNotIn("c99", out)

    def test_deterministic_same_input_same_output(self):
        s = {"kind": "offer_options", "slots": SLOTS}
        self.assertEqual(phrase(s), phrase(s))

    def test_no_slots_does_not_fabricate_a_time(self):
        out = phrase({"kind": "no_slots"})
        self.assertIn("clinic", out.lower())
        self.assertNotIn(":", out.replace("o'clock", ""))  # no time strings invented

    def test_confirm_and_rescheduled_name_the_slot(self):
        self.assertIn("10:00", phrase({"kind": "confirm_slot", "slot": SLOTS[1]}))
        self.assertIn("released", phrase({"kind": "rescheduled", "slot": SLOTS[1]}).lower())

    def test_refusal_passes_through_message(self):
        msg = "I can help you move an existing appointment. For cancellations, contact the clinic."
        self.assertEqual(phrase({"kind": "refusal", "message": msg}), msg)

    def test_write_failed_states_original_unchanged(self):
        self.assertIn("unchanged", phrase({"kind": "write_failed"}).lower())


if __name__ == "__main__":
    unittest.main()
