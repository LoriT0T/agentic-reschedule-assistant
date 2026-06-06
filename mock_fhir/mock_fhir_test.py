"""mock_fhir/mock_fhir_test.py — isolated test of the mock scheduler substrate.

Proves the store's primitives + storage-level invariants, and the REST server's
round-trip — with no other component present.
Run: PYTHONPATH=<project root> python -m unittest mock_fhir.mock_fhir_test
"""
from __future__ import annotations

import json
import threading
import unittest
import urllib.request
import urllib.error

from mock_fhir.store import FhirStore, SlotUnavailable, NotFound
from mock_fhir.server import make_server
from mock_fhir.seed import seed


class TestStore(unittest.TestCase):
    def setUp(self):
        self.store = FhirStore()
        self.ids = seed(self.store)

    def test_seed_gives_patient_exactly_one_booked_appointment(self):
        self.assertEqual(self.store.appointment_count("patient-1", "booked"), 1)
        booked = self.store.get_booked_appointments("patient-1")
        self.assertEqual(booked[0]["slot"], "slot-c-cur")

    def test_search_free_slots_returns_only_free_in_department_sorted(self):
        slots = self.store.search_free_slots("Cardiology")
        ids = [s["id"] for s in slots]
        # free cardio slots: past, c1, c2, c3  (cur + taken are busy; derm excluded)
        self.assertIn("slot-c1", ids)
        self.assertIn("slot-c-past", ids)            # still FREE (not-past filtering is slot_validator's job)
        self.assertNotIn("slot-c-cur", ids)          # busy (current appt)
        self.assertNotIn("slot-c-taken", ids)        # busy (patient-2)
        self.assertNotIn("slot-d1", ids)             # other department
        self.assertEqual(ids, sorted(ids, key=lambda i: [s["start"] for s in slots if s["id"] == i][0]))

    def test_create_appointment_marks_slot_busy(self):
        self.store.create_appointment("patient-1", "slot-c1")
        self.assertEqual(self.store.get_slot("slot-c1")["status"], "busy")

    def test_create_on_busy_slot_is_rejected(self):
        with self.assertRaises(SlotUnavailable):
            self.store.create_appointment("patient-1", "slot-c-taken")

    def test_create_on_unknown_slot_or_patient_raises_not_found(self):
        with self.assertRaises(NotFound):
            self.store.create_appointment("patient-1", "no-such-slot")
        with self.assertRaises(NotFound):
            self.store.create_appointment("no-such-patient", "slot-c1")

    def test_cancel_frees_slot_and_is_idempotent(self):
        appt = self.store.get_booked_appointments("patient-1")[0]
        self.store.cancel_appointment(appt["id"])
        self.assertEqual(self.store.get_slot("slot-c-cur")["status"], "free")
        self.assertEqual(self.store.appointment_count("patient-1", "booked"), 0)
        # idempotent: cancelling again does not error or change state
        self.store.cancel_appointment(appt["id"])
        self.assertEqual(self.store.get_slot("slot-c-cur")["status"], "free")

    def test_reads_are_deep_copied(self):
        s = self.store.get_slot("slot-c1")
        s["status"] = "tampered"
        self.assertEqual(self.store.get_slot("slot-c1")["status"], "free")


class TestServer(unittest.TestCase):
    def setUp(self):
        self.store = FhirStore()
        self.ids = seed(self.store)
        self.server = make_server(self.store)
        self.port = self.server.server_address[1]
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()

    def _url(self, path):
        return f"http://127.0.0.1:{self.port}{path}"

    def _get(self, path):
        with urllib.request.urlopen(self._url(path)) as r:
            return r.status, json.loads(r.read().decode())

    def _post(self, path, body):
        data = json.dumps(body).encode()
        req = urllib.request.Request(self._url(path), data=data, method="POST",
                                     headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(req) as r:
            return r.status, json.loads(r.read().decode())

    def test_get_patient(self):
        status, body = self._get("/Patient/patient-1")
        self.assertEqual(status, 200)
        self.assertEqual(body["name"], "Alex Doe")

    def test_get_booked_appointments_bundle(self):
        status, body = self._get("/Appointment?patient=patient-1&status=booked")
        self.assertEqual(status, 200)
        self.assertEqual(body["total"], 1)
        self.assertEqual(body["entry"][0]["resource"]["slot"], "slot-c-cur")

    def test_get_free_slots_bundle(self):
        status, body = self._get("/Slot?department=Cardiology&status=free")
        self.assertEqual(status, 200)
        ids = [e["resource"]["id"] for e in body["entry"]]
        self.assertIn("slot-c1", ids)
        self.assertNotIn("slot-c-cur", ids)

    def test_post_appointment_then_conflict(self):
        status, appt = self._post("/Appointment", {"patient": "patient-1", "slot": "slot-c1"})
        self.assertEqual(status, 201)
        self.assertEqual(appt["status"], "booked")
        # booking the same now-busy slot returns 409
        with self.assertRaises(urllib.error.HTTPError) as ctx:
            self._post("/Appointment", {"patient": "patient-1", "slot": "slot-c1"})
        self.assertEqual(ctx.exception.code, 409)
        ctx.exception.close()  # release the error response fp (avoids ResourceWarning)

    def test_cancel_via_operation(self):
        appt = self.store.get_booked_appointments("patient-1")[0]
        status, body = self._post(f"/Appointment/{appt['id']}/$cancel", {})
        self.assertEqual(status, 200)
        self.assertEqual(body["status"], "cancelled")


if __name__ == "__main__":
    unittest.main()
