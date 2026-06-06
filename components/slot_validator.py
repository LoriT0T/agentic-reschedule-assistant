"""components/slot_validator.py — compute the valid, ordered slot set.

ONE concern (deterministic): given raw slots and constraints, return exactly the
slots that are OFFERABLE, in a fixed deterministic order.

Owned rules (the home for these invariants):
  - right department,
  - status == free (not already taken),
  - start strictly AFTER `now` (not in the past),
  - NEVER returns a slot that was not in the input  (no fabricated slot),
  - deterministic order: ascending start, tie-broken by id.

Pure function: no I/O, no model, no scheduler connection. The orchestrator passes
in raw slots fetched via the Scheduler interface; this unit only filters/orders.
"""
from __future__ import annotations

from datetime import datetime, timezone


def _as_dt(v) -> datetime:
    dt = v if isinstance(v, datetime) else datetime.fromisoformat(v)
    return dt.astimezone(timezone.utc)


def valid_slots(raw_slots: list[dict], *, department: str, now, limit: int | None = None) -> list[dict]:
    """Return the offerable subset of `raw_slots`, soonest first.

    A slot is offerable iff it is in `department`, has status "free", and starts
    strictly after `now`. Malformed slots (missing keys) are dropped, never crash.
    The result is always a subset of the input (no slot is ever invented).
    """
    now_dt = _as_dt(now)
    offerable: list[dict] = []
    for s in raw_slots:
        if s.get("department") != department:
            continue
        if s.get("status") != "free":
            continue
        start = s.get("start")
        if start is None:
            continue
        try:
            if _as_dt(start) <= now_dt:
                continue
        except (ValueError, TypeError):
            continue  # unparseable start → not offerable
        offerable.append(s)
    offerable.sort(key=lambda s: (_as_dt(s["start"]), s.get("id", "")))
    return offerable if limit is None else offerable[:limit]
