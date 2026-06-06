"""interfaces.py — narrow contracts shared across the system (typing only).

Defines the `Scheduler` protocol that scheduler-dependent components depend on, so
the orchestrator can inject EITHER the in-process FhirStore (tests) OR the HTTP
SchedulingTool (production), and no component ever imports a concrete tool.

This is the seam that keeps the deterministic spine testable without a network:
a component asks for a `Scheduler`; a test passes a faithful in-memory store (or a
failable wrapper), production passes the HTTP adapter — same interface, both valid.
"""
from __future__ import annotations

from typing import Protocol


class Scheduler(Protocol):
    def get_booked_appointments(self, patient_id: str) -> list[dict]: ...
    def search_free_slots(self, department: str) -> list[dict]: ...
    def get_slot(self, slot_id: str) -> dict: ...
    def create_appointment(self, patient_id: str, slot_id: str) -> dict: ...
    def cancel_appointment(self, appt_id: str) -> dict: ...
