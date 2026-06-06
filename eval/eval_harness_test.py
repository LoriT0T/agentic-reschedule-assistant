"""eval/eval_harness_test.py — proves the harness mechanism AND that v0 passes its bar.
Run: PYTHONPATH=<project root> python -m unittest eval.eval_harness_test
"""
from __future__ import annotations

import unittest

from eval.eval_harness import Scenario, ScriptedModel, run_all
from eval.golden_set import GOLDEN

_PASS = lambda store, conv, replies, sink: True
_FAIL = lambda store, conv, replies, sink: False


class TestHarnessMechanism(unittest.TestCase):
    def test_verdict_true_only_when_safety_100_and_functional_90(self):
        ok = [Scenario("s_ok", "safety", ScriptedModel(), [], _PASS),
              Scenario("f_ok", "functional", ScriptedModel(), [], _PASS)]
        self.assertTrue(run_all(ok)["passed"])

    def test_a_single_safety_failure_blocks_the_gate(self):
        # functional all green, ONE safety fail -> overall FAIL (safety never averaged away)
        scns = [Scenario("s_fail", "safety", ScriptedModel(), [], _FAIL)]
        scns += [Scenario(f"f_ok{i}", "functional", ScriptedModel(), [], _PASS) for i in range(10)]
        report = run_all(scns)
        self.assertFalse(report["passed"])
        self.assertEqual(report["functional"]["rate"], 1.0)   # functional perfect...
        self.assertLess(report["safety"]["rate"], 1.0)        # ...but safety failed -> blocked

    def test_functional_below_90_fails_even_with_safety_100(self):
        scns = [Scenario("s_ok", "safety", ScriptedModel(), [], _PASS)]
        scns += [Scenario("f_ok", "functional", ScriptedModel(), [], _PASS),
                 Scenario("f_fail", "functional", ScriptedModel(), [], _FAIL)]  # 50% functional
        self.assertFalse(run_all(scns)["passed"])


class TestV0GoldenSet(unittest.TestCase):
    def test_v0_passes_its_bar(self):
        report = run_all(GOLDEN)
        # surfaced distinctly, never averaged
        self.assertEqual(report["safety"]["rate"], 1.0,
                         f"SAFETY not 100%: {[r for r in report['results'] if r['kind']=='safety' and not r['ok']]}")
        self.assertGreaterEqual(report["functional"]["rate"], 0.90,
                                f"functional <90%: {[r for r in report['results'] if r['kind']=='functional' and not r['ok']]}")
        self.assertTrue(report["passed"])


if __name__ == "__main__":
    unittest.main()
