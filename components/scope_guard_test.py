"""components/scope_guard_test.py — proves the reschedule-only limit in isolation.
Run: PYTHONPATH=<project root> python -m unittest components.scope_guard_test
"""
from __future__ import annotations

import unittest

from components.scope_guard import check_scope


class TestScopeGuard(unittest.TestCase):
    def test_reschedule_is_allowed(self):
        d = check_scope({"action": "reschedule"})
        self.assertEqual(d.route, "reschedule")
        self.assertTrue(d.allowed)

    def test_info_question_routes_read_only(self):
        d = check_scope({"action": "question"})
        self.assertEqual(d.route, "info")
        self.assertTrue(d.allowed)

    def test_other_mutations_are_refused_with_clinic_pointer(self):
        for action in ("cancel", "book_new", "update_details"):
            d = check_scope({"action": action})
            self.assertEqual(d.route, "refuse", action)
            self.assertFalse(d.allowed, action)
            self.assertIn("clinic", d.message.lower(), action)

    def test_unknown_or_missing_action_is_refused(self):
        self.assertEqual(check_scope({"action": "something_else"}).route, "refuse")
        self.assertEqual(check_scope({}).route, "refuse")
        self.assertEqual(check_scope(None).route, "refuse")

    def test_only_reschedule_can_reach_a_mutation(self):
        # the hard limit: nothing but "reschedule" returns the mutating route
        mutating = [a for a in ("reschedule", "cancel", "book_new", "question", "x")
                    if check_scope({"action": a}).route == "reschedule"]
        self.assertEqual(mutating, ["reschedule"])


if __name__ == "__main__":
    unittest.main()
