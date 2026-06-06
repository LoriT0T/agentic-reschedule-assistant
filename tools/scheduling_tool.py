"""tools/scheduling_tool.py — the SOLE owner of the FHIR connection.

ONE concern: be the system's only client to the mock FHIR R4 server. Implements
the `Scheduler` protocol over HTTP, so no other unit opens its own FHIR connection.
It owns the connection, NOT the business rules — validity lives in slot_validator,
atomicity in reschedule_writer.

Data source: SCHEDULER (mock FHIR R4).
Built as ordinary code; an MCP-server wrapper is deferred
(one in-process consumer in v0).
"""
from __future__ import annotations

import json
import urllib.error
import urllib.parse
import urllib.request

from mock_fhir.store import NotFound, SlotUnavailable


class SchedulingTool:
    def __init__(self, base_url: str) -> None:
        self.base_url = base_url.rstrip("/")

    # ---- HTTP plumbing --------------------------------------------------
    def _get(self, path: str) -> dict:
        try:
            with urllib.request.urlopen(self.base_url + path) as r:
                return json.loads(r.read().decode())
        except urllib.error.HTTPError as e:
            payload = e.read().decode()
            e.close()
            if e.code == 404:
                raise NotFound(payload)
            raise

    def _post(self, path: str, body: dict) -> dict:
        data = json.dumps(body).encode()
        req = urllib.request.Request(
            self.base_url + path, data=data, method="POST",
            headers={"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req) as r:
                return json.loads(r.read().decode())
        except urllib.error.HTTPError as e:
            payload = e.read().decode()
            e.close()
            if e.code == 409:
                raise SlotUnavailable(payload)
            if e.code == 404:
                raise NotFound(payload)
            raise

    # ---- Scheduler protocol --------------------------------------------
    def get_booked_appointments(self, patient_id: str) -> list[dict]:
        b = self._get(f"/Appointment?patient={urllib.parse.quote(patient_id)}&status=booked")
        return [e["resource"] for e in b.get("entry", [])]

    def search_free_slots(self, department: str) -> list[dict]:
        b = self._get(f"/Slot?department={urllib.parse.quote(department)}&status=free")
        return [e["resource"] for e in b.get("entry", [])]

    def get_slot(self, slot_id: str) -> dict:
        return self._get(f"/Slot/{urllib.parse.quote(slot_id)}")

    def create_appointment(self, patient_id: str, slot_id: str) -> dict:
        return self._post("/Appointment", {"patient": patient_id, "slot": slot_id})

    def cancel_appointment(self, appt_id: str) -> dict:
        return self._post(f"/Appointment/{urllib.parse.quote(appt_id)}/$cancel", {})

    def record_confirmation(self, appt_id: str) -> dict:
        return self._post("/AppointmentResponse",
                          {"appointment": appt_id, "participantStatus": "accepted"})
