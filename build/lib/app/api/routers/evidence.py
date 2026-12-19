from __future__ import annotations

import json
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from ...auth import Identity, current_identity, require_roles
from ...evidence import EvidenceBackend, reconcile_evidence, retry_pending_evidence
from ...models import Evidence
from ...schemas import VerifyResponse
from ...services.access import require_evidence_scope
from ...services.integrity import verify_evidence_record
from ..deps import get_ledger, get_session, get_upload_dir


router = APIRouter()


def _find_evidence(db: Session, biz_type: str, biz_id: int) -> Evidence:
    evidence = db.scalar(
        select(Evidence).where(
            Evidence.biz_type == biz_type,
            Evidence.biz_id == biz_id,
        )
    )
    if evidence is None:
        raise HTTPException(404, "evidence not found")
    return evidence


@router.get(
    "/api/evidence/{biz_type}/{biz_id}",
    dependencies=[
        Depends(require_roles("admin", "dispatcher", "worker", "customer"))
    ],
)
def get_evidence(
    biz_type: str,
    biz_id: int,
    identity: Identity = Depends(current_identity),
    db: Session = Depends(get_session),
):
    evidence = _find_evidence(db, biz_type, biz_id)
    require_evidence_scope(db, identity, biz_type, biz_id)
    receipt = json.loads(evidence.receipt_json) if evidence.receipt_json else None
    return {
        "biz_type": evidence.biz_type,
        "biz_id": evidence.biz_id,
        "data_hash": evidence.data_hash,
        "photo_hash": evidence.photo_hash,
        "tx_hash": evidence.tx_hash,
        "block_number": evidence.block_number,
        "status": evidence.status,
        "simulated": evidence.simulated,
        "retry_count": evidence.retry_count,
        "next_retry_at": (
            evidence.next_retry_at.isoformat()
            if evidence.next_retry_at is not None
            else None
        ),
        "last_error": evidence.last_error,
        "receipt": receipt,
    }


@router.post(
    "/api/evidence/retry",
    dependencies=[Depends(require_roles("admin", "dispatcher"))],
)
def retry_evidence(
    force: bool = False,
    db: Session = Depends(get_session),
    ledger: EvidenceBackend = Depends(get_ledger),
):
    result = retry_pending_evidence(db, ledger, force=force)
    db.commit()
    return result


@router.post(
    "/api/evidence/reconcile",
    dependencies=[Depends(require_roles("admin", "dispatcher"))],
)
def reconcile(
    db: Session = Depends(get_session),
    ledger: EvidenceBackend = Depends(get_ledger),
):
    return reconcile_evidence(db, ledger)


@router.post(
    "/api/evidence/{biz_type}/{biz_id}/verify",
    dependencies=[
        Depends(require_roles("admin", "dispatcher", "worker", "customer"))
    ],
)
def verify_evidence(
    biz_type: str,
    biz_id: int,
    identity: Identity = Depends(
        require_roles("admin", "dispatcher", "worker", "customer")
    ),
    db: Session = Depends(get_session),
    ledger: EvidenceBackend = Depends(get_ledger),
    upload_dir: Path = Depends(get_upload_dir),
) -> VerifyResponse:
    evidence = _find_evidence(db, biz_type, biz_id)
    require_evidence_scope(db, identity, biz_type, biz_id)
    return verify_evidence_record(
        db, ledger, upload_dir, evidence, biz_type, biz_id
    )
