"""Dispatch durable charging segmentation jobs."""
from core.errors import DomainError
from domain.segmentation_jobs import segment


def run(conn, kind, payload):
    if kind != "segment_charging_session":
        raise DomainError(422, "Unknown charging worker job")
    return segment(conn, payload["code"], payload["revision"])
