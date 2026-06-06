"""mock_fhir/server.py — a minimal FHIR R4-subset REST API over an FhirStore.

ONE concern: translate HTTP requests into FhirStore primitive calls and FHIR-ish
JSON responses. It owns no scheduling logic — it is a thin REST surface over the
store, so the rest of the system can integrate over a real network boundary.

Endpoints used by the flow:
  GET  /Patient/{id}
  GET  /Appointment?patient={id}&status=booked      -> Bundle
  GET  /Slot?department={dept}&status=free          -> Bundle
  POST /Appointment            {patient, slot}      -> created Appointment | 409
  POST /Appointment/{id}/$cancel                    -> cancelled Appointment
  POST /AppointmentResponse    {appointment, participantStatus}
"""
from __future__ import annotations

import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse, parse_qs

from mock_fhir.store import FhirStore, NotFound, SlotUnavailable


def _bundle(resources: list[dict]) -> dict:
    return {"resourceType": "Bundle", "type": "searchset",
            "total": len(resources), "entry": [{"resource": r} for r in resources]}


def make_handler(store: FhirStore):
    class Handler(BaseHTTPRequestHandler):
        # silence default request logging in tests
        def log_message(self, *args) -> None:  # noqa: D401
            return

        def _send(self, code: int, payload: dict) -> None:
            body = json.dumps(payload).encode()
            self.send_response(code)
            self.send_header("Content-Type", "application/fhir+json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def _read_json(self) -> dict:
            length = int(self.headers.get("Content-Length", 0))
            if length == 0:
                return {}
            return json.loads(self.rfile.read(length).decode())

        # ---- GET ----------------------------------------------------------
        def do_GET(self) -> None:
            parsed = urlparse(self.path)
            parts = [p for p in parsed.path.split("/") if p]
            q = parse_qs(parsed.query)
            try:
                if len(parts) == 2 and parts[0] == "Patient":
                    return self._send(200, store.get_patient(parts[1]))
                if len(parts) == 2 and parts[0] == "Slot":
                    return self._send(200, store.get_slot(parts[1]))
                if len(parts) == 1 and parts[0] == "Appointment":
                    patient = q.get("patient", [None])[0]
                    appts = store.get_booked_appointments(patient) if patient else []
                    return self._send(200, _bundle(appts))
                if len(parts) == 1 and parts[0] == "Slot":
                    dept = q.get("department", [None])[0]
                    slots = store.search_free_slots(dept) if dept else []
                    return self._send(200, _bundle(slots))
                self._send(404, {"resourceType": "OperationOutcome", "issue": "unknown path"})
            except NotFound as e:
                self._send(404, {"resourceType": "OperationOutcome", "issue": str(e)})

        # ---- POST ---------------------------------------------------------
        def do_POST(self) -> None:
            parsed = urlparse(self.path)
            parts = [p for p in parsed.path.split("/") if p]
            try:
                if parts == ["Appointment"]:
                    body = self._read_json()
                    appt = store.create_appointment(body["patient"], body["slot"])
                    return self._send(201, appt)
                if len(parts) == 3 and parts[0] == "Appointment" and parts[2] == "$cancel":
                    return self._send(200, store.cancel_appointment(parts[1]))
                if parts == ["AppointmentResponse"]:
                    body = self._read_json()
                    resp = store.record_appointment_response(
                        body["appointment"], body["participantStatus"])
                    return self._send(201, resp)
                self._send(404, {"resourceType": "OperationOutcome", "issue": "unknown path"})
            except SlotUnavailable as e:
                self._send(409, {"resourceType": "OperationOutcome", "issue": str(e)})
            except NotFound as e:
                self._send(404, {"resourceType": "OperationOutcome", "issue": str(e)})

    return Handler


def make_server(store: FhirStore, host: str = "127.0.0.1", port: int = 0) -> ThreadingHTTPServer:
    """Return a ThreadingHTTPServer bound to an ephemeral port (port=0).
    Caller reads the chosen port from `server.server_address[1]`."""
    return ThreadingHTTPServer((host, port), make_handler(store))
