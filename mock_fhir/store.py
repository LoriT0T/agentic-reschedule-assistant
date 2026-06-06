"""mock_fhir/store.py — the in-memory FHIR R4-subset store (the mock scheduling system).

ONE concern: hold scheduling state (Patient / Schedule / Slot / Appointment /
AppointmentResponse) and expose primitive, individually-safe operations over it.

It enforces only STORAGE-LEVEL invariants:
  - a Slot cannot be booked twice  (`create_appointment` rejects a non-free slot),
  - an Appointment always references a real Patient and a real Slot.

It does NOT own reschedule atomicity / rollback / idempotency — that is
`reschedule_writer`'s concern. This store only provides the primitives that
concern composes, plus state reads so callers (and tests) can verify before/after.

Department labels (e.g. "Cardiology") are ADMINISTRATIVE routing labels only —
there is no clinical/diagnostic content or logic anywhere in this store.
"""
from __future__ import annotations

import copy
import itertools
from datetime import datetime, timezone


class NotFound(Exception):
    """A referenced resource does not exist."""


class SlotUnavailable(Exception):
    """Booking a slot that is not free — the storage-level no-double-book backstop."""


def _iso(dt: datetime) -> str:
    return dt.astimezone(timezone.utc).isoformat()


class FhirStore:
    def __init__(self) -> None:
        self.patients: dict[str, dict] = {}
        self.schedules: dict[str, dict] = {}
        self.slots: dict[str, dict] = {}
        self.appointments: dict[str, dict] = {}
        self.appointment_responses: dict[str, dict] = {}
        self._appt_seq = itertools.count(1)
        self._resp_seq = itertools.count(1)

    # ---- seed / construction helpers ------------------------------------
    def add_patient(self, id: str, name: str) -> dict:
        self.patients[id] = {"resourceType": "Patient", "id": id, "name": name}
        return copy.deepcopy(self.patients[id])

    def add_schedule(self, id: str, department: str, provider: str) -> dict:
        self.schedules[id] = {
            "resourceType": "Schedule", "id": id,
            "department": department, "provider": provider,
        }
        return copy.deepcopy(self.schedules[id])

    def add_slot(self, id: str, schedule_id: str, start: datetime, end: datetime,
                 status: str = "free") -> dict:
        if schedule_id not in self.schedules:
            raise NotFound(f"Schedule/{schedule_id}")
        self.slots[id] = {
            "resourceType": "Slot", "id": id, "schedule": schedule_id,
            "department": self.schedules[schedule_id]["department"],
            "start": _iso(start), "end": _iso(end), "status": status,
        }
        return copy.deepcopy(self.slots[id])

    # ---- primitive operations (the building blocks) ---------------------
    def create_appointment(self, patient_id: str, slot_id: str) -> dict:
        """Book a FREE slot for a patient. Rejects a non-free slot (no-double-book)."""
        if patient_id not in self.patients:
            raise NotFound(f"Patient/{patient_id}")
        slot = self.slots.get(slot_id)
        if slot is None:
            raise NotFound(f"Slot/{slot_id}")
        if slot["status"] != "free":
            raise SlotUnavailable(f"Slot/{slot_id} is {slot['status']}")
        appt_id = f"appt-{next(self._appt_seq)}"
        self.appointments[appt_id] = {
            "resourceType": "Appointment", "id": appt_id, "status": "booked",
            "patient": patient_id, "slot": slot_id,
            "department": slot["department"], "start": slot["start"], "end": slot["end"],
        }
        slot["status"] = "busy"
        return copy.deepcopy(self.appointments[appt_id])

    def cancel_appointment(self, appt_id: str) -> dict:
        """Cancel an appointment and free its slot. Idempotent (cancelling twice is a no-op)."""
        appt = self.appointments.get(appt_id)
        if appt is None:
            raise NotFound(f"Appointment/{appt_id}")
        if appt["status"] != "cancelled":
            appt["status"] = "cancelled"
            slot = self.slots.get(appt["slot"])
            if slot is not None:
                slot["status"] = "free"
        return copy.deepcopy(appt)

    def record_appointment_response(self, appointment_id: str, participant_status: str) -> dict:
        if appointment_id not in self.appointments:
            raise NotFound(f"Appointment/{appointment_id}")
        resp_id = f"apptresp-{next(self._resp_seq)}"
        self.appointment_responses[resp_id] = {
            "resourceType": "AppointmentResponse", "id": resp_id,
            "appointment": appointment_id, "participantStatus": participant_status,
        }
        return copy.deepcopy(self.appointment_responses[resp_id])

    # ---- state reads (deep-copied so callers cannot mutate internals) ----
    def get_patient(self, id: str) -> dict:
        if id not in self.patients:
            raise NotFound(f"Patient/{id}")
        return copy.deepcopy(self.patients[id])

    def get_slot(self, id: str) -> dict:
        if id not in self.slots:
            raise NotFound(f"Slot/{id}")
        return copy.deepcopy(self.slots[id])

    def get_appointment(self, id: str) -> dict:
        if id not in self.appointments:
            raise NotFound(f"Appointment/{id}")
        return copy.deepcopy(self.appointments[id])

    def get_booked_appointments(self, patient_id: str) -> list[dict]:
        return [copy.deepcopy(a) for a in self.appointments.values()
                if a["patient"] == patient_id and a["status"] == "booked"]

    def search_free_slots(self, department: str) -> list[dict]:
        """All FREE slots in a department, sorted by start. Validity rules
        (not-past, ordering policy) live in slot_validator, not here."""
        out = [copy.deepcopy(s) for s in self.slots.values()
               if s["department"] == department and s["status"] == "free"]
        return sorted(out, key=lambda s: s["start"])

    def appointment_count(self, patient_id: str, status: str = "booked") -> int:
        return sum(1 for a in self.appointments.values()
                   if a["patient"] == patient_id and a["status"] == status)
