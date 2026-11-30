"""Re-fit a signed idle refund after a self-test is discovered; post only the shortfall."""
from datetime import timedelta

from psycopg.types.json import Jsonb

from core.errors import DomainError
from core.jobs import enqueue
from domain import claims
from domain.contracts import TICK_SECONDS
from domain.gate_reconciliation import gate_for
from domain.meter_ingestion import samples_for
from domain.plug_sessions import lock_session
from domain.power_mixture import classify
from domain.service_calendar import during
from domain.tail_policy import assessment

STEP = timedelta(seconds=TICK_SECONDS)
MIN_PRESENT = 8


def _find(conn, reference, *, lock=False):
    query = "SELECT * FROM fee_corrections WHERE reference=%s"
    if lock:
        query += " FOR UPDATE"
    row = conn.execute(query, (reference,)).fetchone()
    if row is None:
        raise DomainError(404, "Fee correction not found")
    return row


def _lock_dispute(conn, dispute_ref):
    """Serialise signing per dispute so simultaneous slips see each other's refunds."""
    conn.execute("SELECT 1 FROM idle_disputes WHERE reference=%s FOR UPDATE", (dispute_ref,))


def _confirmed_windows(conn, dispute_ref, exclude_reference):
    """Self-test windows already confirmed by signed corrections on this dispute."""
    rows = conn.execute(
        """
        SELECT service_ref,service_started_at,service_ended_at
        FROM fee_corrections
        WHERE dispute_ref=%s AND status='signed' AND reference<>%s
        ORDER BY service_ref
        """, (dispute_ref, exclude_reference),
    ).fetchall()
    return [
        {"reference": row["service_ref"], "started_at": row["service_started_at"],
         "ended_at": row["service_ended_at"]}
        for row in rows
    ]


def _spans(conn, plug, correction):
    """Every meter window to exclude: the calendar plus this and all signed self-tests."""
    spans = [
        {"reference": row["reference"], "started_at": row["started_at"], "ended_at": row["ended_at"]}
        for row in during(conn, plug["bay_code"], plug["connected_at"], plug["unplugged_at"])
    ]
    spans += _confirmed_windows(conn, correction["dispute_ref"], correction["reference"])
    spans.append({
        "reference": correction["service_ref"],
        "started_at": correction["service_started_at"],
        "ended_at": correction["service_ended_at"],
    })
    return spans


def _timeline(conn, plug, spans):
    """Whole-tick ledger: any tick a self-test touches becomes a maintenance window."""
    samples = {row["tick_at"]: row for row in samples_for(conn, plug["code"])}
    rows = []
    tick = plug["connected_at"]
    while tick < plug["unplugged_at"]:
        references = sorted({
            span["reference"] for span in spans
            if span["started_at"] < tick + STEP and span["ended_at"] > tick
        })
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


def _refit(conn, plug, correction):
    if gate_for(conn, plug["code"]) is None:
        raise DomainError(409, "A complete gate ticket pair is required")
    spans = _spans(conn, plug, correction)
    rows = _timeline(conn, plug, spans)
    if any(row["meter_state"] == "missing" for row in rows):
        raise DomainError(409, "Meter evidence is incomplete on ticks no self-test covers")
    if sum(row["meter_state"] == "present" for row in rows) < MIN_PRESENT:
        raise DomainError(409, "Too few remaining intervals to separate charger states")
    result = classify(rows)
    result["basis"] = {
        "evidence_revision": plug["evidence_revision"],
        "evidence_sha256": result["evidence_sha256"],
        "model_seed": result["model_seed"],
        "sample_count": result["sample_count"],
        "service_refs": sorted({span["reference"] for span in spans}),
    }
    return {**result, **assessment(result["intervals"])}


def _enqueue_analysis(conn, reference):
    job = enqueue(conn, "analyse_fee_correction", {"reference": reference})
    return conn.execute(
        "UPDATE fee_corrections SET status='pending',analysis_job=%s,held_reason=NULL,basis=NULL,"
        "excluded_minutes=NULL,supported_idle_minutes=NULL "
        "WHERE reference=%s RETURNING *",
        (job["id"], reference),
    ).fetchone()


def file(conn, dispute_ref, filing, actor):
    case = claims.case_detail(conn, dispute_ref)
    plug, _ = lock_session(conn, case["session_code"])
    if case["credit_cents"] is None:
        raise DomainError(409, "The original fee decision must be signed before a correction is filed")
    if filing.started_at >= plug["unplugged_at"] or filing.ended_at <= plug["connected_at"]:
        raise DomainError(409, "The self-test window does not touch this plug interval")
    booked = conn.execute(
        "SELECT started_at,ended_at,bay_code FROM service_blocks WHERE reference=%s",
        (filing.service_ref,),
    ).fetchone()
    if booked is not None and (booked["started_at"] != filing.started_at
                               or booked["ended_at"] != filing.ended_at
                               or booked["bay_code"] != plug["bay_code"]):
        raise DomainError(409, "A different maintenance block already uses this self-test reference")
    conn.execute(
        """
        INSERT INTO fee_corrections(reference,dispute_ref,service_ref,service_started_at,
                                    service_ended_at,service_category,created_by,reason)
        VALUES (%s,%s,%s,%s,%s,%s,%s,%s)
        """,
        (filing.reference, dispute_ref, filing.service_ref, filing.started_at,
         filing.ended_at, filing.category, actor, filing.reason),
    )
    return _enqueue_analysis(conn, filing.reference)


def analyse(conn, reference, job_id=None):
    preview = _find(conn, reference)
    case = claims.case_detail(conn, preview["dispute_ref"])
    plug, _ = lock_session(conn, case["session_code"])
    correction = _find(conn, reference, lock=True)
    if correction["status"] != "pending" or (job_id is not None and correction["analysis_job"] != job_id):
        # Already resolved, or a newer analysis was queued after this job.
        return correction
    try:
        result = _refit(conn, plug, correction)
    except DomainError as exc:
        return conn.execute(
            "UPDATE fee_corrections SET status='held',held_reason=%s,basis=NULL,"
            "excluded_minutes=NULL,supported_idle_minutes=NULL WHERE reference=%s RETURNING *",
            (exc.detail, reference),
        ).fetchone()
    return conn.execute(
        """
        UPDATE fee_corrections SET status='ready',held_reason=NULL,basis=%s,
               excluded_minutes=%s,supported_idle_minutes=%s
        WHERE reference=%s RETURNING *
        """,
        (Jsonb(result["basis"]), result["excluded_minutes"], result["supported_idle_minutes"], reference),
    ).fetchone()


def _cumulative_refunded(conn, dispute_ref):
    original = conn.execute(
        "SELECT credit_cents FROM fee_decisions WHERE dispute_ref=%s", (dispute_ref,),
    ).fetchone()
    original_cents = original["credit_cents"] if original else 0
    supplements = conn.execute(
        "SELECT COALESCE(SUM(supplementary_cents),0) AS total FROM fee_corrections "
        "WHERE dispute_ref=%s AND status='signed'", (dispute_ref,),
    ).fetchone()["total"]
    return original_cents + supplements


def _activate_self_test(conn, plug, correction):
    """Make the newly confirmed self-test effective for the whole bay, with the refund."""
    existing = conn.execute(
        "SELECT started_at,ended_at,category,bay_code FROM service_blocks WHERE reference=%s",
        (correction["service_ref"],),
    ).fetchone()
    if existing is not None:
        if (existing["started_at"] != correction["service_started_at"]
                or existing["ended_at"] != correction["service_ended_at"]
                or existing["bay_code"] != plug["bay_code"]):
            raise DomainError(409, "A different maintenance block already uses this self-test reference")
        return
    conn.execute(
        """
        INSERT INTO service_blocks(reference,bay_code,started_at,ended_at,category)
        VALUES (%s,%s,%s,%s,%s)
        """,
        (correction["service_ref"], plug["bay_code"], correction["service_started_at"],
         correction["service_ended_at"], correction["service_category"]),
    )


def sign(conn, reference, approval, actor):
    pending = _find(conn, reference)
    case = claims.case_detail(conn, pending["dispute_ref"])
    plug, bay = lock_session(conn, case["session_code"])
    _lock_dispute(conn, pending["dispute_ref"])
    correction = _find(conn, reference, lock=True)
    if correction["status"] == "signed":
        return correction  # Idempotent replay: hand back the original supplementary receipt.
    if case["opened_by"] == actor:
        raise DomainError(409, "A different operator must file the dispute before this supervisor signs")
    if correction["status"] == "held":
        raise DomainError(409, f"Correction is held for manual review: {correction['held_reason']}")
    if correction["status"] != "ready":
        raise DomainError(409, "The correction analysis has not completed")
    if correction["analysis_job"] != approval.analysis_job:
        raise DomainError(409, "The supplied analysis is not the current correction analysis")
    job = conn.execute(
        "SELECT status,payload,result FROM jobs WHERE id=%s", (approval.analysis_job,),
    ).fetchone()
    if (job is None or job["status"] != "succeeded" or correction["basis"] is None
            or job["payload"].get("reference") != reference):
        raise DomainError(409, "A completed analysis for this correction is required")
    result = job["result"]
    expected = sorted({span["reference"] for span in _spans(conn, plug, correction)})
    if (result.get("basis", {}).get("service_refs") != expected
            or result["basis"].get("evidence_revision") != plug["evidence_revision"]):
        # Another slip confirmed a self-test (or the calendar moved) since this fit.
        # Re-queue and return the slip for re-review instead of posting on a stale basis.
        _enqueue_analysis(conn, reference)
        conn.commit()
        raise DomainError(409, "Review basis changed; the correction was returned for re-analysis")
    cumulative = _cumulative_refunded(conn, correction["dispute_ref"])
    assessed = max(0, case["billed_idle_minutes"] - result["supported_idle_minutes"]) * bay["idle_rate_cents"]
    supplementary = max(0, assessed - cumulative)
    _activate_self_test(conn, plug, correction)
    return conn.execute(
        """
        UPDATE fee_corrections
        SET status='signed',signed_by=%s,rationale=%s,signed_at=now(),
            assessed_cents=%s,cumulative_refunded_cents=%s,supplementary_cents=%s,total_refund_cents=%s
        WHERE reference=%s RETURNING *
        """,
        (actor, approval.rationale, assessed, cumulative, supplementary,
         cumulative + supplementary, reference),
    ).fetchone()


def detail(conn, reference):
    return _find(conn, reference)


def receipt(conn, reference):
    record = _find(conn, reference)
    if record["status"] != "signed":
        raise DomainError(404, "No correction decision has been signed")
    return record


def listing(conn, dispute_ref):
    claims.case_detail(conn, dispute_ref)
    rows = conn.execute(
        "SELECT * FROM fee_corrections WHERE dispute_ref=%s ORDER BY created_at,reference",
        (dispute_ref,),
    ).fetchall()
    return {"corrections": rows, "cumulative_refunded_cents": _cumulative_refunded(conn, dispute_ref)}
