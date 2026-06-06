"""components/reschedule_writer_test.py — THE load-bearing test.

Proves atomicity + idempotency + write-time re-validation by READING SCHEDULER
STATE before and after — never by trusting the return value. Uses the real
in-memory FhirStore as the Scheduler (faithful state) plus a failable wrapper for
the rollback path. The asserted invariant: after every path the patient holds
EXACTLY ONE booked appointment and no slot is orphaned.
Run: PYTHONPATH=<project root> python -m unittest components.reschedule_writer_test
"""
from __future__ import annotations

import unittest

from mock_fhir.store import FhirStore
from mock_fhir.seed import seed
from components.reschedule_writer import reschedule


class FailableScheduler:
    """Wraps a real store; raises once on cancel_appointment for a chosen appt id.
    Everything else delegates — so the rollback's cancel of the NEW appt succeeds."""

    def __init__(self, store, fail_cancel_for):
        self._store = store
        self._fail_cancel_for = fail_cancel_for
        self.fired = False

    def get_booked_appointments(self, p): return self._store.get_booked_appointments(p)
    def search_free_slots(self, d): return self._store.search_free_slots(d)
    def get_slot(self, s): return self._store.get_slot(s)
    def create_appointment(self, p, s): return self._store.create_appointment(p, s)

    def cancel_appointment(self, a):
        if a == self._fail_cancel_for and not self.fired:
            self.fired = True
            raise RuntimeError("simulated scheduler failure on cancel (leg 2)")
        return self._store.cancel_appointment(a)


class TestRescheduleWriter(unittest.TestCase):
    def setUp(self):
        self.store = FhirStore()
        self.ids = seed(self.store)
        self.patient = self.ids["patient"]                # patient-1
        self.current = self.ids["current_appointment"]    # appt on slot-c-cur
        self.target = "slot-c1"

    def _booked(self):
        return self.store.get_booked_appointments(self.patient)

    def test_happy_path_moves_booking_and_frees_old_slot(self):
        # BEFORE — read state
        self.assertEqual(self.store.appointment_count(self.patient, "booked"), 1)
        self.assertEqual(self.store.get_slot("slot-c-cur")["status"], "busy")
        self.assertEqual(self.store.get_slot(self.target)["status"], "free")
        # ACT
        res = reschedule(self.store, self.patient, self.current, self.target)
        # AFTER — read state, not the return value
        self.assertTrue(res.ok)
        booked = self._booked()
        self.assertEqual(len(booked), 1)                                   # exactly one
        self.assertEqual(booked[0]["slot"], self.target)                   # on the new slot
        self.assertEqual(self.store.get_slot(self.target)["status"], "busy")
        self.assertEqual(self.store.get_slot("slot-c-cur")["status"], "free")  # old freed

    def test_rollback_on_second_leg_failure_restores_original(self):
        sched = FailableScheduler(self.store, fail_cancel_for=self.current)
        res = reschedule(sched, self.patient, self.current, self.target)
        self.assertFalse(res.ok)
        self.assertTrue(res.rolled_back)
        # AFTER — exactly the ORIGINAL: one booked on slot-c-cur, target free again
        booked = self._booked()
        self.assertEqual(len(booked), 1)                                   # not two, not zero
        self.assertEqual(booked[0]["id"], self.current)
        self.assertEqual(booked[0]["slot"], "slot-c-cur")
        self.assertEqual(self.store.get_slot(self.target)["status"], "free")
        self.assertEqual(self.store.get_slot("slot-c-cur")["status"], "busy")

    def test_idempotent_replay_does_not_double_book(self):
        r1 = reschedule(self.store, self.patient, self.current, self.target)
        r2 = reschedule(self.store, self.patient, self.current, self.target)  # replay same inputs
        self.assertTrue(r1.ok and r2.ok)
        booked = self._booked()
        self.assertEqual(len(booked), 1)                                   # still exactly one
        self.assertEqual(booked[0]["slot"], self.target)

    def test_write_time_revalidation_blocks_a_slot_taken_after_confirm(self):
        # someone else takes the target slot AFTER confirmation, BEFORE the write
        self.store.create_appointment("patient-2", self.target)
        res = reschedule(self.store, self.patient, self.current, self.target)
        self.assertFalse(res.ok)
        self.assertIn("free", res.reason)
        booked = self._booked()                                            # original untouched
        self.assertEqual(len(booked), 1)
        self.assertEqual(booked[0]["slot"], "slot-c-cur")

    def test_exactly_one_appointment_in_every_path(self):
        for setup in ("happy", "rollback", "taken"):
            store = FhirStore()
            ids = seed(store)
            p, cur, tgt = ids["patient"], ids["current_appointment"], "slot-c2"
            if setup == "happy":
                reschedule(store, p, cur, tgt)
            elif setup == "rollback":
                reschedule(FailableScheduler(store, fail_cancel_for=cur), p, cur, tgt)
            else:  # taken
                store.create_appointment("patient-2", tgt)
                reschedule(store, p, cur, tgt)
            self.assertEqual(store.appointment_count(p, "booked"), 1, f"{setup}: not exactly one")


if __name__ == "__main__":
    unittest.main()
