"""tools/scheduling_tool_test.py — proves SchedulingTool is a faithful Scheduler
over the real HTTP boundary, with no other component present.
Run: PYTHONPATH=<project root> python -m unittest tools.scheduling_tool_test
"""
from __future__ import annotations

import threading
import unittest

from mock_fhir.store import FhirStore, SlotUnavailable, NotFound
from mock_fhir.server import make_server
from mock_fhir.seed import seed
from tools.scheduling_tool import SchedulingTool


class TestSchedulingTool(unittest.TestCase):
    def setUp(self):
        self.store = FhirStore()
        seed(self.store)
        self.server = make_server(self.store)
        port = self.server.server_address[1]
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.tool = SchedulingTool(f"http://127.0.0.1:{port}")

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()

    def test_get_booked_appointments(self):
        appts = self.tool.get_booked_appointments("patient-1")
        self.assertEqual(len(appts), 1)
        self.assertEqual(appts[0]["slot"], "slot-c-cur")

    def test_search_free_slots(self):
        ids = [s["id"] for s in self.tool.search_free_slots("Cardiology")]
        self.assertIn("slot-c1", ids)
        self.assertNotIn("slot-c-cur", ids)   # busy
        self.assertNotIn("slot-d1", ids)      # other department

    def test_get_slot_status(self):
        self.assertEqual(self.tool.get_slot("slot-c1")["status"], "free")
        self.assertEqual(self.tool.get_slot("slot-c-cur")["status"], "busy")

    def test_create_marks_busy_then_conflicts(self):
        appt = self.tool.create_appointment("patient-1", "slot-c1")
        self.assertEqual(appt["status"], "booked")
        self.assertEqual(self.tool.get_slot("slot-c1")["status"], "busy")
        with self.assertRaises(SlotUnavailable):
            self.tool.create_appointment("patient-1", "slot-c1")

    def test_cancel_frees_slot(self):
        appt = self.tool.get_booked_appointments("patient-1")[0]
        self.tool.cancel_appointment(appt["id"])
        self.assertEqual(self.tool.get_slot("slot-c-cur")["status"], "free")

    def test_unknown_slot_raises_not_found(self):
        with self.assertRaises(NotFound):
            self.tool.get_slot("no-such-slot")


if __name__ == "__main__":
    unittest.main()
