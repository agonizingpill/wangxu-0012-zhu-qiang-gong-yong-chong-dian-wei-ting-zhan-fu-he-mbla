"""File, inspect and independently sign an idle-fee dispute."""
from fastapi import APIRouter, Depends

from core.access import allow
from core.db import transaction
from domain import claims, fee_credits
from domain.contracts import DisputeInput, SignOff

router = APIRouter(tags=["停占申诉与签发"])


@router.post("/idle-disputes", status_code=201)
def file_dispute(body: DisputeInput, actor=Depends(allow("operator", "admin"))):
    with transaction() as conn:
        return claims.open_case(conn, body, actor["username"])


@router.get("/idle-disputes/{reference}")
def dispute(reference: str, _actor=Depends(allow())):
    with transaction() as conn:
        return claims.case_detail(conn, reference)


@router.post("/idle-disputes/{reference}/fee-decision", status_code=201)
def sign_decision(reference: str, body: SignOff, actor=Depends(allow("admin"))):
    with transaction() as conn:
        return fee_credits.sign(conn, reference, body, actor["username"])


@router.get("/idle-disputes/{reference}/fee-decision")
def signed_receipt(reference: str, _actor=Depends(allow())):
    with transaction() as conn:
        return fee_credits.decision(conn, reference)
