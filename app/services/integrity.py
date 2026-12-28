from __future__ import annotations

import json
from pathlib import Path

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..evidence import (
    EvidenceBackend,
    acceptance_payload,
    canonical_hash,
    order_payload,
    settlement_payload,
    transfer_payload,
)
from ..models import (
    Acceptance,
    Evidence,
    PlantTransfer,
    Settlement,
    WorkOrder,
    WorkPhoto,
)
from ..photos import combine_photo_hashes, file_sha256, resolve_photo
from ..schemas import VerifyResponse


def photo_integrity(
    db: Session,
    order_id: int,
    root: Path,
    expected_hash: str | None,
) -> tuple[bool, str | None]:
    photos = db.scalars(
        select(WorkPhoto)
        .where(WorkPhoto.order_id == order_id)
        .order_by(WorkPhoto.id)
    ).all()
    if not photos:
        return (expected_hash is None, None)

    hashes: list[str | None] = []
    consistent = True
    for photo in photos:
        try:
            path = resolve_photo(root, photo.path)
        except HTTPException:
            consistent = False
            hashes.append(None)
            continue
        if not path.is_file():
            consistent = False
            hashes.append(None)
            continue
        current = file_sha256(path)
        if current != photo.sha256:
            consistent = False
        hashes.append(current)

    if any(item is None for item in hashes):
        actual = None
    else:
        actual = combine_photo_hashes(
            [item for item in hashes if item is not None]
        )
    if expected_hash is not None and actual != expected_hash:
        consistent = False
    return (consistent, actual)


def current_payload_for(db: Session, biz_type: str, biz_id: int) -> dict:
    if biz_type == "WORK_ORDER":
        record = db.get(WorkOrder, biz_id)
        if record is None:
            raise HTTPException(404, "work order not found")
        return order_payload(record)
    if biz_type == "ACCEPTANCE":
        record = db.get(Acceptance, biz_id)
        if record is None:
            raise HTTPException(404, "acceptance not found")
        return acceptance_payload(record)
    if biz_type == "TRANSFER":
        record = db.get(PlantTransfer, biz_id)
        if record is None:
            raise HTTPException(404, "transfer not found")
        return transfer_payload(record)
    if biz_type == "SETTLEMENT":
        record = db.get(Settlement, biz_id)
        if record is None:
            raise HTTPException(404, "settlement not found")
        return settlement_payload(record)
    raise HTTPException(400, "unsupported evidence type")


def verify_evidence_record(
    db: Session,
    ledger: EvidenceBackend,
    upload_dir: Path,
    evidence: Evidence,
    biz_type: str,
    biz_id: int,
) -> VerifyResponse:
    payload = current_payload_for(db, biz_type, biz_id)

    frozen_payload = json.loads(evidence.payload_json)
    # A status transition is a new lifecycle event. Verify the immutable
    # fields captured when the evidence was created; the mutable status
    # is evidenced separately by the acceptance record.
    current_payload = dict(payload)
    if "status" in frozen_payload:
        current_payload["status"] = frozen_payload["status"]
    current_hash = canonical_hash(current_payload)
    chain_hash = ledger.read_hash(biz_type, biz_id)
    if evidence.simulated:
        chain_ok = True
    elif getattr(ledger, "requires_remote_hash", True):
        chain_ok = chain_hash is not None and chain_hash == evidence.data_hash
    else:
        chain_ok = True
    consistent = (
        current_hash
        == canonical_hash(frozen_payload)
        == evidence.data_hash
        and chain_ok
    )
    photos_consistent = True
    current_photo_hash = None
    if biz_type == "WORK_ORDER":
        photos_consistent, current_photo_hash = photo_integrity(
            db, biz_id, upload_dir, evidence.photo_hash
        )
        if evidence.photo_hash is not None and not photos_consistent:
            consistent = False
    return VerifyResponse(
        consistent=consistent,
        expected_hash=evidence.data_hash,
        actual_hash=current_hash,
        photo_hash=current_photo_hash,
        photos_consistent=photos_consistent,
        evidence_status=evidence.status,
        simulated=evidence.simulated,
    )
