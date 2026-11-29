"""Queue immutable evidence revisions and save model output in worker receipts."""
from core.errors import DomainError
from core.jobs import enqueue
from domain.interval_evidence import verify_coverage
from domain.plug_sessions import assert_evidence_open, lock_session
from domain.power_mixture import classify
from domain.tail_policy import assessment


def submit(conn, code):
    plug, _ = lock_session(conn, code)
    assert_evidence_open(conn, code)
    verify_coverage(conn, plug)
    if plug["current_job"] is not None:
        prior = conn.execute(
            "SELECT id,kind,status FROM jobs WHERE id=%s", (plug["current_job"],),
        ).fetchone()
        if prior and prior["status"] != "failed":
            return prior
    job = enqueue(conn, "segment_charging_session", {"code": code, "revision": plug["evidence_revision"]})
    conn.execute("UPDATE plug_sessions SET current_job=%s WHERE code=%s", (job["id"], code))
    return job


def segment(conn, code, revision):
    plug, _ = lock_session(conn, code)
    if plug["evidence_revision"] != revision:
        raise DomainError(409, "Evidence changed after this segmentation job was queued")
    result = classify(verify_coverage(conn, plug))
    return {
        "session_code": code, "evidence_revision": revision,
        **assessment(result["intervals"]), **result,
    }
