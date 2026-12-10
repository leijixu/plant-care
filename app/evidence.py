from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from typing import Any, Protocol

from sqlalchemy import select
from sqlalchemy.orm import Session

from .models import Acceptance, Evidence, WorkOrder


def canonical_hash(payload: dict[str, Any]) -> str:
    raw = json.dumps(
        payload,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    ).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()


def order_payload(order: WorkOrder) -> dict[str, Any]:
    return {
        "id": order.id,
        "task_id": order.task_id,
        "worker_id": order.worker_id,
        "work_time": order.work_time,
        "operation": order.operation,
        "dosage": order.dosage,
        "remark": order.remark,
        "status": order.status,
    }


def acceptance_payload(acceptance: Acceptance) -> dict[str, Any]:
    return {
        "id": acceptance.id,
        "order_id": acceptance.order_id,
        "checker_id": acceptance.checker_id,
        "result": acceptance.result,
        "comment": acceptance.comment,
        "check_time": acceptance.check_time,
    }


@dataclass(frozen=True)
class Receipt:
    tx_hash: str
    block_number: int


class EvidenceBackend(Protocol):
    def write(self, biz_type: str, biz_id: int, data_hash: str) -> Receipt: ...

    def read_hash(self, biz_type: str, biz_id: int) -> str | None: ...


class LocalLedger:
    """Deterministic local backend used by tests and offline demonstrations."""

    requires_remote_hash = False

    def __init__(self) -> None:
        self._records: dict[tuple[str, int], tuple[str, Receipt]] = {}

    def write(self, biz_type: str, biz_id: int, data_hash: str) -> Receipt:
        key = (biz_type, biz_id)
        if key in self._records:
            return self._records[key][1]
        receipt = Receipt(
            tx_hash="0x" + hashlib.sha256(f"{biz_type}:{biz_id}:{data_hash}".encode()).hexdigest(),
            block_number=len(self._records) + 1,
        )
        self._records[key] = (data_hash, receipt)
        return receipt

    def read_hash(self, biz_type: str, biz_id: int) -> str | None:
        record = self._records.get((biz_type, biz_id))
        return record[0] if record else None


def create_evidence(
    db: Session,
    backend: EvidenceBackend,
    biz_type: str,
    biz_id: int,
    payload: dict[str, Any],
) -> Evidence:
    existing = db.scalar(
        select(Evidence).where(
            Evidence.biz_type == biz_type,
            Evidence.biz_id == biz_id,
        )
    )
    if existing:
        return existing
    data_hash = canonical_hash(payload)
    receipt = backend.write(biz_type, biz_id, data_hash)
    evidence = Evidence(
        biz_type=biz_type,
        biz_id=biz_id,
        payload_json=json.dumps(
            payload,
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
        ),
        data_hash=data_hash,
        tx_hash=receipt.tx_hash,
        block_number=receipt.block_number,
    )
    db.add(evidence)
    db.flush()
    return evidence

