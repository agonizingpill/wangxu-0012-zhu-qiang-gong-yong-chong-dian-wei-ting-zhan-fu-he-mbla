"""Append meter exports atomically while preserving previous primary-source readings."""
from core.errors import DomainError
from domain.contracts import TICK_SECONDS
from domain.plug_sessions import assert_evidence_open, lock_session, touch_evidence


def append_export(conn, code, export):
    plug, bay = lock_session(conn, code)
    assert_evidence_open(conn, code)
    inserted = 0
    seen = set()
    for tick in export.ticks:
        timestamp = tick.tick_at
        offset = (timestamp - plug["connected_at"]).total_seconds()
        if timestamp in seen:
            raise DomainError(422, "A meter export repeats the same interval")
        seen.add(timestamp)
        if offset < 0 or offset % TICK_SECONDS or timestamp >= plug["unplugged_at"]:
            raise DomainError(409, "Meter tick is outside the plug interval or misaligned")
        if tick.watt_hours * 3600 / TICK_SECONDS > 1.05 * float(bay["max_kw"]) * 1000:
            raise DomainError(409, "Metered energy exceeds this connector's 5-minute capacity")
        existing = conn.execute(
            """
            SELECT watt_hours,active_seconds FROM meter_ticks
            WHERE session_code=%s AND tick_at=%s
            """, (code, timestamp),
        ).fetchone()
        reading = {"watt_hours": tick.watt_hours, "active_seconds": tick.active_seconds}
        if existing is not None:
            if existing != reading:
                raise DomainError(409, "Stored meter reading conflicts with the new export")
            continue
        conn.execute(
            """
            INSERT INTO meter_ticks(session_code,tick_at,watt_hours,active_seconds,export_ref)
            VALUES (%s,%s,%s,%s,%s)
            """, (code, timestamp, tick.watt_hours, tick.active_seconds, export.export_ref),
        )
        inserted += 1
    if inserted:
        touch_evidence(conn, code)
    return {"session_code": code, "inserted": inserted, "already_recorded": len(export.ticks) - inserted}


def samples_for(conn, code):
    return conn.execute(
        "SELECT tick_at,watt_hours,active_seconds,export_ref FROM meter_ticks "
        "WHERE session_code=%s ORDER BY tick_at", (code,),
    ).fetchall()
