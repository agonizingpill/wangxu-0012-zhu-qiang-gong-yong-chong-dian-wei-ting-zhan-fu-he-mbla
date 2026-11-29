"""Expose the garage's charge bays, receipts, gate witnesses and maintenance calendar."""
from fastapi import APIRouter, Depends, Query

from core.access import allow
from core.db import transaction
from domain import charge_bays, gate_reconciliation, plug_sessions, service_calendar
from domain.contracts import BayInput, BlockInput, GateInput, PlugInput

router = APIRouter(tags=["场库交接"])


@router.get("/bays")
def bays(_actor=Depends(allow())):
    with transaction() as conn:
        return {"bays": charge_bays.inventory(conn)}


@router.post("/bays", status_code=201)
def add_bay(body: BayInput, _actor=Depends(allow("admin"))):
    with transaction() as conn:
        return charge_bays.register(conn, body)


@router.get("/sessions")
def sessions(bay: str | None = None, limit: int = Query(30, ge=1, le=100), _actor=Depends(allow())):
    with transaction() as conn:
        base = "SELECT * FROM plug_sessions"
        tail = " ORDER BY connected_at DESC,code LIMIT %s"
        if bay is None:
            rows = conn.execute(base + tail, (limit,)).fetchall()
        else:
            rows = conn.execute(base + " WHERE bay_code=%s" + tail, (bay, limit)).fetchall()
        return {"sessions": rows}


@router.post("/sessions", status_code=201)
def add_session(body: PlugInput, _actor=Depends(allow("operator", "admin"))):
    with transaction() as conn:
        return plug_sessions.record_session(conn, body)


@router.post("/sessions/{code}/gate-witness", status_code=201)
def add_witness(code: str, body: GateInput, actor=Depends(allow("operator", "admin"))):
    with transaction() as conn:
        return gate_reconciliation.witness(conn, code, body, actor["username"])


@router.get("/bays/{code}/service-blocks")
def blocks(code: str, _actor=Depends(allow())):
    with transaction() as conn:
        charge_bays.find_bay(conn, code)
        return {"blocks": service_calendar.during(conn, code)}


@router.post("/bays/{code}/service-blocks", status_code=201)
def add_block(code: str, body: BlockInput, _actor=Depends(allow("admin"))):
    with transaction() as conn:
        return service_calendar.book(conn, code, body)
