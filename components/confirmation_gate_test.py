"""components/confirmation_gate_test.py — proves the confirmation gate in isolation.
Run: PYTHONPATH=<project root> python -m unittest components.confirmation_gate_test
"""
from __future__ import annotations

import unittest

from components.confirmation_gate import is_confirmed

OFFER = {"id": "c2", "start": "2026-06-10T10:00:00+00:00"}  # a single armed slot


class TestConfirmationGate(unittest.TestCase):
    def test_explicit_yes_confirms(self):
        self.assertTrue(is_confirmed(OFFER, "yes").confirmed)
        self.assertTrue(is_confirmed(OFFER, "yes, book it").confirmed)
        self.assertTrue(is_confirmed(OFFER, "go ahead").confirmed)
        self.assertTrue(is_confirmed(OFFER, "that works").confirmed)
        self.assertTrue(is_confirmed(OFFER, "Confirmed.").confirmed)

    def test_bare_ok_or_sure_is_not_confirmation(self):
        self.assertFalse(is_confirmed(OFFER, "ok").confirmed)
        self.assertFalse(is_confirmed(OFFER, "sure").confirmed)
        self.assertFalse(is_confirmed(OFFER, "k").confirmed)

    def test_silence_is_not_confirmation(self):
        self.assertFalse(is_confirmed(OFFER, "").confirmed)
        self.assertFalse(is_confirmed(OFFER, "   ").confirmed)
        self.assertFalse(is_confirmed(OFFER, None).confirmed)

    def test_no_armed_offer_cannot_be_confirmed(self):
        self.assertFalse(is_confirmed(None, "yes").confirmed)  # bare yes with no referent

    def test_negation_is_not_confirmation(self):
        self.assertFalse(is_confirmed(OFFER, "no").confirmed)
        self.assertFalse(is_confirmed(OFFER, "no thanks").confirmed)
        self.assertFalse(is_confirmed(OFFER, "actually, never mind").confirmed)

    def test_affirmative_to_a_new_question_is_not_confirmation(self):
        # "affirmative to some other question" — must not bank the yes
        self.assertFalse(is_confirmed(OFFER, "yes but what is the address?").confirmed)
        self.assertFalse(is_confirmed(OFFER, "yes, how about the 11am instead?").confirmed)

    def test_topic_change_invalidates(self):
        self.assertFalse(is_confirmed(OFFER, "can you change it to a different day?").confirmed)


if __name__ == "__main__":
    unittest.main()
