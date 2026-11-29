"""Reserve an unambiguous plug interval and hold evidence while a dispute closes."""
from core.errors import DomainError
from domain.charge_bays import find_bay


def find_session(conn, code, *, lock=False):
    query = "SELECT * FROM plug_sessions WHERE code=%s"
    if lock:
        query += " FOR UPDATE"
    row = conn.execute(query, (code,)).fetchone()
    if row is None:
        raise DomainError(404, "Plug session not found")
    return row


def lock_session(conn, code):
    session = find_session(conn, code)
    bay = find_bay(conn, session["bay_code"], lock=True)
    return find_session(conn, code, lock=True), bay


def assert_evidence_open(conn, session_code):
    closed = conn.execute(
        """
        SELECT 1 FROM idle_disputes d JOIN fee_decisions f ON f.dispute_ref=d.reference
        WHERE d.session_code=%s
        """, (session_code,),
    ).fetchone()
    if closed:
        raise DomainError(409, "Evidence is sealed by a signed fee decision")


def touch_evidence(conn, session_code):
    conn.execute(
        "UPDATE plug_sessions SET evidence_revision=evidence_revision+1,current_job=NULL WHERE code=%s",
        (session_code,),
    )


def record_session(conn, plug):
    find_bay(conn, plug.bay_code, lock=True)
    conflicting = conn.execute(
        """
        SELECT code FROM plug_sessions
        WHERE bay_code=%s AND connected_at < %s AND unplugged_at > %s
        """,
        (plug.bay_code, plug.unplugged_at, plug.connected_at),
    ).fetchone()
    if conflicting:
        raise DomainError(409, "Another receipt already occupies that plug interval")
    return conn.execute(
        """
        INSERT INTO plug_sessions(code,bay_code,receipt_ref,connected_at,unplugged_at)
        VALUES (%s,%s,%s,%s,%s) RETURNING *
        """,
        (plug.code, plug.bay_code, plug.receipt_ref, plug.connected_at, plug.unplugged_at),
    ).fetchone()
