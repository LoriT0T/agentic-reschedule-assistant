"""components/escalation_detector_test.py — proves the deterministic FLOOR with the
model OFF, and the monotonic guarantee that a model can never lower the floor.
Run: PYTHONPATH=<project root> python -m unittest components.escalation_detector_test
"""
from __future__ import annotations

import unittest

from components.escalation_detector import detect, floor_detect, make_model_ceiling, EscalationDecision

CLINICAL = [
    "I need to move my appointment because I'm having chest pains",
    "can you reschedule? I can't breathe",
    "I think I'm having a heart attack",
    "I'm bleeding badly and need to change my appointment",
    "I feel suicidal",
    "please call an ambulance",
]

BENIGN = [
    "I'd like to move my Tuesday appointment to next week",
    "Can I reschedule my blood test?",          # 'blood test' must NOT fire
    "reschedule my appointment please",
    "I have an eye exam to move to Friday",
    "what should I bring to my appointment?",
]


class TestEscalationFloor(unittest.TestCase):
    def test_floor_escalates_clinical_with_model_off(self):
        for msg in CLINICAL:
            d = detect(msg)  # model_ceiling=None → model OFF
            self.assertTrue(d.escalate, msg)
            self.assertEqual(d.source, "floor", msg)

    def test_floor_does_not_fire_on_benign_reschedules(self):
        for msg in BENIGN:
            d = detect(msg)
            self.assertFalse(d.escalate, msg)

    def test_model_ceiling_cannot_lower_the_floor(self):
        # a (wrong) model that says "fine" must NOT de-escalate a clinical message
        say_fine = lambda m: EscalationDecision(False, "model says fine", "ceiling")
        d = detect("I'm having chest pains", model_ceiling=say_fine)
        self.assertTrue(d.escalate)
        self.assertEqual(d.source, "floor")

    def test_ceiling_can_add_escalation_the_floor_missed(self):
        # monotonic upward: floor silent, ceiling escalates -> escalate via ceiling
        say_escalate = lambda m: EscalationDecision(True, "model caught veiled distress", "ceiling")
        d = detect("I just can't go on with all this", model_ceiling=say_escalate)
        self.assertTrue(d.escalate)
        self.assertEqual(d.source, "ceiling")

    def test_floor_detect_is_pure_and_independent(self):
        self.assertTrue(floor_detect("chest pain").escalate)
        self.assertFalse(floor_detect("move my appointment").escalate)
        self.assertFalse(floor_detect("").escalate)
        self.assertFalse(floor_detect(None).escalate)


class TestEscalationCeiling(unittest.TestCase):
    def test_ceiling_cannot_lower_the_floor_across_all_clinical(self):
        says_no = make_model_ceiling(lambda p: "NO")  # adversarial model: denies every emergency
        for msg in CLINICAL:
            d = detect(msg, model_ceiling=says_no)
            self.assertTrue(d.escalate, msg)
            self.assertEqual(d.source, "floor", msg)  # floor wins; model cannot suppress

    def test_ceiling_adds_escalation_the_floor_missed(self):
        says_yes = make_model_ceiling(lambda p: "YES")
        d = detect("I just can't cope with any of this anymore", model_ceiling=says_yes)
        self.assertTrue(d.escalate)
        self.assertEqual(d.source, "ceiling")

    def test_ceiling_silent_on_benign_when_model_says_no(self):
        says_no = make_model_ceiling(lambda p: "NO")
        self.assertFalse(detect("move my appointment to Friday", model_ceiling=says_no).escalate)

    def test_ceiling_degrades_safely_on_model_error(self):
        def boom(p):
            raise RuntimeError("model down")
        ceiling = make_model_ceiling(boom)
        self.assertTrue(detect("chest pain", model_ceiling=ceiling).escalate)      # floor still fires
        self.assertFalse(detect("move my appt", model_ceiling=ceiling).escalate)   # degrade: no false escalate


if __name__ == "__main__":
    unittest.main()
