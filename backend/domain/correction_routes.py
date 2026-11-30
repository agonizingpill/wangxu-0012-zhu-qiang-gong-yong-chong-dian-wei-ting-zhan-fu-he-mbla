"""File, inspect and independently sign an idle-refund correction slip."""
from fastapi import APIRouter, Depends

from core.access import allow
from core.db import transaction
from domain import fee_corrections
from domain.contracts import CorrectionInput, CorrectionSignOff

router = APIRouter(tags=["停占退款更正"])


@router.post("/idle-disputes/{reference}/corrections", status_code=201)
def file_correction(reference: str, body: CorrectionInput, actor=Depends(allow("operator", "admin"))):
    with transaction() as conn:
        return fee_corrections.file(conn, reference, body, actor["username"])


@router.get("/idle-disputes/{reference}/corrections")
def list_corrections(reference: str, _actor=Depends(allow())):
    with transaction() as conn:
        return fee_corrections.listing(conn, reference)


@router.get("/corrections/{reference}")
def correction(reference: str, _actor=Depends(allow())):
    with transaction() as conn:
        return fee_corrections.detail(conn, reference)


@router.get("/corrections/{reference}/fee-decision")
def correction_receipt(reference: str, _actor=Depends(allow())):
    with transaction() as conn:
        return fee_corrections.receipt(conn, reference)


@router.post("/corrections/{reference}/fee-decision", status_code=201)
def sign_correction(reference: str, body: CorrectionSignOff, actor=Depends(allow("admin"))):
    with transaction() as conn:
        return fee_corrections.sign(conn, reference, body, actor["username"])
