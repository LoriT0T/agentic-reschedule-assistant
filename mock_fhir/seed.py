"""mock_fhir/seed.py — synthetic, non-clinical fixture data for the mock scheduler.

ONE concern: populate an FhirStore with a known, debuggable starting state.
All data is synthetic; department names are administrative routing labels only.

Reference "today" for the project is 2026-06-04, so slot times below are chosen
to give slot_validator real choices: future-free, a past-but-free slot (must be
dropped as past), an already-busy slot (taken by another patient), the current
appointment's slot (busy), and a different-department slot (must be filtered out).
"""
from __future__ import annotations

from datetime import datetime, timezone

from mock_fhir.store import FhirStore


def _dt(y, mo, d, h, mi=0) -> datetime:
    return datetime(y, mo, d, h, mi, tzinfo=timezone.utc)


def seed(store: FhirStore) -> dict:
    """Populate `store` and return a dict of key ids for tests/wiring."""
    store.add_patient("patient-1", "Alex Doe")
    store.add_patient("patient-2", "Jordan Lee")

    store.add_schedule("sched-cardio", "Cardiology", "Dr. Reed")
    store.add_schedule("sched-derm", "Dermatology", "Dr. Okoro")

    # Cardiology slots
    store.add_slot("slot-c-past", "sched-cardio", _dt(2026, 6, 2, 9), _dt(2026, 6, 2, 9, 30))   # past (free) -> validator drops
    store.add_slot("slot-c-cur",  "sched-cardio", _dt(2026, 6, 8, 14), _dt(2026, 6, 8, 14, 30))  # current appt's slot
    store.add_slot("slot-c1",     "sched-cardio", _dt(2026, 6, 9, 9), _dt(2026, 6, 9, 9, 30))
    store.add_slot("slot-c2",     "sched-cardio", _dt(2026, 6, 10, 10), _dt(2026, 6, 10, 10, 30))
    store.add_slot("slot-c3",     "sched-cardio", _dt(2026, 6, 11, 9), _dt(2026, 6, 11, 9, 30))
    store.add_slot("slot-c-taken", "sched-cardio", _dt(2026, 6, 10, 11), _dt(2026, 6, 10, 11, 30))  # busy via patient-2

    # Dermatology slot (wrong department for a Cardiology reschedule)
    store.add_slot("slot-d1", "sched-derm", _dt(2026, 6, 10, 9), _dt(2026, 6, 10, 9, 30))

    # Bookings (the only way a slot becomes busy)
    current = store.create_appointment("patient-1", "slot-c-cur")     # patient-1's current appointment
    store.create_appointment("patient-2", "slot-c-taken")             # someone else holds this slot

    return {
        "patient": "patient-1",
        "department": "Cardiology",
        "current_appointment": current["id"],
        "current_slot": "slot-c-cur",
        "free_future_slots": ["slot-c1", "slot-c2", "slot-c3"],
        "past_slot": "slot-c-past",
        "taken_slot": "slot-c-taken",
        "other_department_slot": "slot-d1",
    }
