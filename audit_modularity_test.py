"""audit_modularity_test.py — the modularity (compartmentalization) audit, run as a test.

Asserts the build law structurally:
  - no component imports another component (composition flows only through the orchestrator),
  - the orchestrator is the sole assembly point (imports many components),
  - every component ships an isolated test.
Run: PYTHONPATH=<project root> python -m unittest audit_modularity_test
"""
from __future__ import annotations

import os
import re
import unittest

ROOT = os.path.dirname(os.path.abspath(__file__))
COMP = os.path.join(ROOT, "components")


def _component_files():
    return [f for f in os.listdir(COMP)
            if f.endswith(".py") and not f.endswith("_test.py") and f != "__init__.py"]


class TestModularityAudit(unittest.TestCase):
    def test_no_cross_component_imports(self):
        offenders = []
        for f in _component_files():
            with open(os.path.join(COMP, f), encoding="utf-8") as fh:
                for line in fh:
                    s = line.strip()
                    if s.startswith("from components") or s.startswith("import components"):
                        offenders.append(f"{f}: {s}")
        self.assertEqual(offenders, [], f"cross-component imports found: {offenders}")

    def test_orchestrator_is_sole_assembler(self):
        with open(os.path.join(ROOT, "orchestrator.py"), encoding="utf-8") as fh:
            src = fh.read()
        # the orchestrator imports the components block and composes them
        self.assertIn("from components import", src)
        imported = re.search(r"from components import \(([^)]*)\)", src, re.S)
        self.assertIsNotNone(imported, "orchestrator should import the components block")
        names = [n.strip() for n in imported.group(1).split(",") if n.strip()]
        self.assertGreaterEqual(len(names), 5, "orchestrator should assemble many components")

    def test_every_component_has_an_isolated_test(self):
        missing = [f for f in _component_files()
                   if not os.path.exists(os.path.join(COMP, f[:-3] + "_test.py"))]
        self.assertEqual(missing, [], f"components without an isolated test: {missing}")


if __name__ == "__main__":
    unittest.main()
