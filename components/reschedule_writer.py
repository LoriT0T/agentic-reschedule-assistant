"""components/reschedule_writer.py — apply the reschedule atomically.

ONE concern (deterministic) and the most safety-critical unit in the system.
Given the confirmed target slot and the patient's current appointment, move the
patient as ONE transaction:

  0. no-op guard — already on the target slot,
  1. idempotency / interrupted-run recovery by RE-DERIVATION from live state
     (a retry that finds the patient already booked on the target does not create
     a second booking, and completes the cancel if a prior run stopped mid-way),
  2. write-time re-validation — re-read live availability; a fresh confirmation
     does NOT authorize a write if the slot was taken in the interim (confirm→write race),
  3. atomic transaction — book new, then cancel old; if leg 2 fails after leg 1
     succeeded, ROLL BACK (cancel the new booking, freeing the target slot).

Invariant (no double-book + atomicity): after ANY attempt — success
or failure — the patient holds EXACTLY ONE booked appointment and no slot is
orphaned. Forbidden end states: two booked appointments, or zero.

Depends only on the injected `Scheduler` interface — no concrete tool, no model.
`SlotUnavailable` is part of the Scheduler contract (raised by both the store and
the HTTP adapter); it is imported from the substrate where it is defined.
"""
from __future__ import annotations

from dataclasses import dataclass

from mock_fhir.store import SlotUnavailable


@dataclass
class RescheduleResult:
    ok: bool
    reason: str
    new_appointment_id: str | None = None
    rolled_back: bool = False


def reschedule(scheduler, patient_id: str, current_appointment_id: str,
               target_slot_id: str) -> RescheduleResult:
    booked = scheduler.get_booked_appointments(patient_id)

    # 0. no-op guard: current appointment already on the target slot
    current = next((a for a in booked if a["id"] == current_appointment_id), None)
    if current is not None and current.get("slot") == target_slot_id:
        return RescheduleResult(True, "already on the target slot (no-op)",
                                new_appointment_id=current_appointment_id)

    # 1. idempotency / interrupted-run recovery by re-derivation
    booked_on_target = [a for a in booked if a.get("slot") == target_slot_id]
    if booked_on_target:
        still_old = any(a["id"] == current_appointment_id for a in booked)
        if still_old:
            scheduler.cancel_appointment(current_appointment_id)  # forward-complete to exactly-one
            return RescheduleResult(True, "idempotent recovery: completed cancel of old appointment",
                                    new_appointment_id=booked_on_target[0]["id"])
        return RescheduleResult(True, "idempotent: already booked on target",
                                new_appointment_id=booked_on_target[0]["id"])

    # 2. write-time re-validation (closes the confirm→write race)
    slot = scheduler.get_slot(target_slot_id)
    if slot.get("status") != "free":
        return RescheduleResult(False, "target slot is no longer free at write time")

    # 3. atomic transaction: book new, then free old; roll back if leg 2 fails
    try:
        new_appt = scheduler.create_appointment(patient_id, target_slot_id)   # leg 1
    except SlotUnavailable:
        return RescheduleResult(False, "target slot was taken at booking")

    try:
        scheduler.cancel_appointment(current_appointment_id)                  # leg 2
    except Exception as e:  # noqa: BLE001 — ANY leg-2 failure must trigger rollback
        scheduler.cancel_appointment(new_appt["id"])  # rollback leg 1 → frees the target slot
        return RescheduleResult(False, f"second leg failed; rolled back to original ({e})",
                                rolled_back=True)

    return RescheduleResult(True, "rescheduled", new_appointment_id=new_appt["id"])
