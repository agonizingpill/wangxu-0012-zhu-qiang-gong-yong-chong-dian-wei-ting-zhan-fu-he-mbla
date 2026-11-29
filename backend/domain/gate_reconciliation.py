"""Reconcile the entry and exit ticket pair against the plug-session clocks."""
from core.errors import DomainError
from domain.plug_sessions import assert_evidence_open, lock_session, touch_evidence


def witness(conn, code, gate, actor):
    plug, _ = lock_session(conn, code)
    assert_evidence_open(conn, code)
    if gate.entered_at > plug["connected_at"] or gate.exited_at < plug["unplugged_at"]:
        raise DomainError(409, "Gate tickets do not cover the complete plug interval")
    record = conn.execute(
        """
        INSERT INTO gate_witnesses(session_code,arrival_ticket,departure_ticket,entered_at,exited_at,recorded_by)
        VALUES (%s,%s,%s,%s,%s,%s) RETURNING *
        """,
        (code, gate.arrival_ticket, gate.departure_ticket, gate.entered_at, gate.exited_at, actor),
    ).fetchone()
    touch_evidence(conn, code)
    return record


def gate_for(conn, code):
    return conn.execute("SELECT * FROM gate_witnesses WHERE session_code=%s", (code,)).fetchone()
