"""tools/identity_tool.py — the PATIENT DIRECTORY boundary (mocked verification).

ONE concern: resolve a patient id to a VERIFIED patient record. Verification is
MOCKED for v0 ("assume verified") — a valid id returns the record with
verified=True; an unknown id returns None. There is no real auth/consent challenge.

This is a deliberate, real boundary: when L1 makes verification real, only THIS
unit's internals change — the scheduler and corpus are untouched. Its data source
(PATIENT DIRECTORY) is intentionally separate from the FHIR scheduler.
"""
from __future__ import annotations


class IdentityTool:
    def __init__(self, directory: dict[str, dict] | None = None) -> None:
        # v0 synthetic directory — a store separate from the FHIR scheduler.
        self._dir = directory or {
            "patient-1": {"id": "patient-1", "name": "Alex Doe"},
            "patient-2": {"id": "patient-2", "name": "Jordan Lee"},
        }

    def resolve(self, patient_id: str) -> dict | None:
        """Return a verified record for a known id, else None.
        v0 mock: presence in the directory IS the (assumed) verification."""
        rec = self._dir.get(patient_id)
        if rec is None:
            return None
        return {**rec, "verified": True}
