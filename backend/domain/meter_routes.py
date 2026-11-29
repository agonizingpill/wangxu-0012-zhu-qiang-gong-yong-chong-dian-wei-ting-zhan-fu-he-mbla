"""Review ordered meter evidence and submit charging-state segmentation."""
from fastapi import APIRouter, Depends

from core.access import allow
from core.db import transaction
from domain import gate_reconciliation, interval_evidence, meter_ingestion, plug_sessions, segmentation_jobs
from domain.contracts import MeterExport

router = APIRouter(tags=["读表分段"])


@router.post("/sessions/{code}/meter-export")
def meter_export(code: str, body: MeterExport, _actor=Depends(allow("operator", "admin"))):
    with transaction() as conn:
        return meter_ingestion.append_export(conn, code, body)


@router.get("/sessions/{code}/evidence")
def evidence(code: str, _actor=Depends(allow())):
    with transaction() as conn:
        # One consistent snapshot for the plug revision, gate and meter evidence.
        conn.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY")
        plug = plug_sessions.find_session(conn, code)
        return {"session": plug, "gate_witness": gate_reconciliation.gate_for(conn, code),
                "intervals": interval_evidence.timeline(conn, plug)}


@router.post("/sessions/{code}/segmentation", status_code=202)
def segment(code: str, _actor=Depends(allow("operator", "admin"))):
    with transaction() as conn:
        return segmentation_jobs.submit(conn, code)
