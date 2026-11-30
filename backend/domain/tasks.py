"""Dispatch durable charging segmentation and fee-correction jobs."""
from core.errors import DomainError
from domain import fee_corrections
from domain.segmentation_jobs import segment

CORRECTION_FIELDS = (
    "reference", "dispute_ref", "service_ref", "status", "held_reason", "basis",
    "excluded_minutes", "supported_idle_minutes",
)


def run(conn, job_id, kind, payload):
    if kind == "segment_charging_session":
        return segment(conn, payload["code"], payload["revision"])
    if kind == "analyse_fee_correction":
        record = fee_corrections.analyse(conn, payload["reference"], job_id)
        return {field: record[field] for field in CORRECTION_FIELDS}
    raise DomainError(422, "Unknown charging worker job")
