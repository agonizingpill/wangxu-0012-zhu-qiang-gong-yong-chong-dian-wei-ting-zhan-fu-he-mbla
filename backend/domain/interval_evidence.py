"""Construct the full five-minute evidence ledger and intersect service windows."""
from collections import Counter
from datetime import timedelta

from core.errors import DomainError
from domain.contracts import TICK_SECONDS
from domain.gate_reconciliation import gate_for
from domain.meter_ingestion import samples_for
from domain.service_calendar import during

STEP = timedelta(seconds=TICK_SECONDS)


def timeline(conn, plug):
    samples = {row["tick_at"]: row for row in samples_for(conn, plug["code"])}
    blocks = during(conn, plug["bay_code"], plug["connected_at"], plug["unplugged_at"])
    rows = []
    tick = plug["connected_at"]
    while tick < plug["unplugged_at"]:
        references = [
            row["reference"] for row in blocks
            if row["started_at"] < tick + STEP and row["ended_at"] > tick
        ]
        reading = samples.get(tick)
        rows.append({
            "tick_at": tick.isoformat(),
            "meter_state": "maintenance" if references else ("present" if reading else "missing"),
            "service_references": references,
            "watt_hours": reading["watt_hours"] if reading else None,
            "active_seconds": reading["active_seconds"] if reading else None,
            "export_ref": reading["export_ref"] if reading else None,
        })
        tick += STEP
    return rows


def verify_coverage(conn, plug):
    if gate_for(conn, plug["code"]) is None:
        raise DomainError(409, "A complete gate ticket pair is required")
    rows = timeline(conn, plug)
    counts = Counter(row["meter_state"] for row in rows)
    if counts["missing"]:
        raise DomainError(409, "Meter evidence is incomplete outside registered maintenance")
    if counts["present"] < 8:
        raise DomainError(409, "At least 8 billable-evidence intervals are required for separation")
    return rows
