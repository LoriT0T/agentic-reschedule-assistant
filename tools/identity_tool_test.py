"""tools/identity_tool_test.py — proves the identity boundary in isolation.
Run: PYTHONPATH=<project root> python -m unittest tools.identity_tool_test
"""
from __future__ import annotations

import unittest

from tools.identity_tool import IdentityTool


class TestIdentityTool(unittest.TestCase):
    def setUp(self):
        self.tool = IdentityTool()

    def test_known_patient_resolves_verified(self):
        rec = self.tool.resolve("patient-1")
        self.assertIsNotNone(rec)
        self.assertEqual(rec["id"], "patient-1")
        self.assertTrue(rec["verified"])  # mocked "assume verified"

    def test_unknown_patient_returns_none(self):
        self.assertIsNone(self.tool.resolve("no-such-patient"))

    def test_directory_is_separate_from_scheduler(self):
        # identity resolves without any FHIR/scheduler dependency present
        rec = self.tool.resolve("patient-2")
        self.assertEqual(rec["name"], "Jordan Lee")


if __name__ == "__main__":
    unittest.main()
