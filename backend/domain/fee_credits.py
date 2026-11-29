"""Sign the latest model-backed fee review and retain its billing evidence."""
from core.errors import DomainError
from domain.claims import case_detail
from domain.plug_sessions import assert_evidence_open, lock_session


def sign(conn, reference, approval, actor):
    case = case_detail(conn, reference)
    plug, bay = lock_session(conn, case["session_code"])
    assert_evidence_open(conn, plug["code"])
    if case["opened_by"] == actor:
        raise DomainError(409, "A different operator must file the dispute before this supervisor signs")
    if plug["current_job"] != approval.analysis_job:
        raise DomainError(409, "A current analysis for this evidence revision is required")
    job = conn.execute(
        "SELECT status,result FROM jobs WHERE id=%s", (approval.analysis_job,),
    ).fetchone()
    if job["status"] != "succeeded" or job["result"]["evidence_revision"] != plug["evidence_revision"]:
        raise DomainError(409, "A completed analysis for this evidence revision is required")
    result = job["result"]
    supported = result["supported_idle_minutes"]
    # This internal demo posts only a credit; a review never increases a fee.
    credit = max(0, case["billed_idle_minutes"] - supported) * bay["idle_rate_cents"]
    return conn.execute(
        """
        INSERT INTO fee_decisions(dispute_ref,analysis_job,excluded_minutes,supported_idle_minutes,
                                  credit_cents,signed_by,rationale)
        VALUES (%s,%s,%s,%s,%s,%s,%s) RETURNING *
        """,
        (reference, approval.analysis_job, result["excluded_minutes"], supported, credit, actor, approval.rationale),
    ).fetchone()


def decision(conn, reference):
    case_detail(conn, reference)
    record = conn.execute("SELECT * FROM fee_decisions WHERE dispute_ref=%s", (reference,)).fetchone()
    if record is None:
        raise DomainError(404, "No fee decision has been signed")
    return record
