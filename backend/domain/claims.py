"""Attach one itemized idle-charge dispute to an occupied plug receipt."""
from core.errors import DomainError
from domain.plug_sessions import lock_session


def open_case(conn, filing, actor):
    plug, _ = lock_session(conn, filing.session_code)
    if filing.billed_idle_minutes > (plug["unplugged_at"] - plug["connected_at"]).total_seconds() / 60:
        raise DomainError(409, "Billed idle minutes exceed the entire plug interval")
    return conn.execute(
        """
        INSERT INTO idle_disputes(reference,session_code,billed_idle_minutes,opened_by,reason)
        VALUES (%s,%s,%s,%s,%s) RETURNING *
        """,
        (filing.reference, filing.session_code, filing.billed_idle_minutes, actor, filing.reason),
    ).fetchone()


def case_detail(conn, reference):
    record = conn.execute(
        """
        SELECT d.*, p.receipt_ref,p.evidence_revision,p.current_job,f.credit_cents,
               CASE WHEN f.dispute_ref IS NOT NULL THEN 'signed' ELSE 'open' END AS status
        FROM idle_disputes d JOIN plug_sessions p ON d.session_code=p.code
        LEFT JOIN fee_decisions f ON f.dispute_ref=d.reference WHERE d.reference=%s
        """, (reference,),
    ).fetchone()
    if record is None:
        raise DomainError(404, "Idle-charge dispute not found")
    return record
