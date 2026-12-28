from __future__ import annotations

import hashlib
import json
import logging
import os
import subprocess
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from typing import Any, Protocol

from sqlalchemy import select
from sqlalchemy.orm import Session

from .models import Acceptance, Evidence, PlantTransfer, Settlement, WorkOrder


logger = logging.getLogger(__name__)


def canonical_hash(payload: dict[str, Any]) -> str:
    raw = json.dumps(
        payload,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    ).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()


def order_payload(order: WorkOrder) -> dict[str, Any]:
    payload = {
        "id": order.id,
        "task_id": order.task_id,
        "worker_id": order.worker_id,
        "work_time": order.work_time,
        "operation": order.operation,
        "dosage": order.dosage,
        "remark": order.remark,
        "status": order.status,
    }
    if order.disease_id is not None:
        payload["disease_id"] = order.disease_id
    return payload


def acceptance_payload(acceptance: Acceptance) -> dict[str, Any]:
    return {
        "id": acceptance.id,
        "order_id": acceptance.order_id,
        "checker_id": acceptance.checker_id,
        "result": acceptance.result,
        "comment": acceptance.comment,
        "check_time": acceptance.check_time,
    }


def transfer_payload(transfer: PlantTransfer) -> dict[str, Any]:
    return {
        "id": transfer.id,
        "plant_id": transfer.plant_id,
        "from_site_id": transfer.from_site_id,
        "to_site_id": transfer.to_site_id,
        "transfer_type": transfer.transfer_type,
        "quantity": transfer.quantity,
        "reason": transfer.reason,
        "operator_id": transfer.operator_id,
        "occurred_at": transfer.occurred_at,
        "photo_sha256": transfer.photo_sha256,
    }


def settlement_payload(settlement: Settlement) -> dict[str, Any]:
    amount = Decimal(settlement.amount).quantize(Decimal("0.01"))
    return {
        "id": settlement.id,
        "customer_id": settlement.customer_id,
        "period_start": settlement.period_start.isoformat(),
        "period_end": settlement.period_end.isoformat(),
        "amount": format(amount, ".2f"),
        "task_count": settlement.task_count,
    }


@dataclass(frozen=True)
class Receipt:
    tx_hash: str
    block_number: int
    simulated: bool = False
    backend: str = ""


class EvidenceBackend(Protocol):
    def write(self, biz_type: str, biz_id: int, data_hash: str) -> Receipt: ...

    def read_hash(self, biz_type: str, biz_id: int) -> str | None: ...


class LocalLedger:
    """Deterministic local backend used by tests and offline demonstrations."""

    requires_remote_hash = False
    simulated = True
    volatile = True

    def __init__(self) -> None:
        self._records: dict[tuple[str, int], tuple[str, Receipt]] = {}

    def write(self, biz_type: str, biz_id: int, data_hash: str) -> Receipt:
        key = (biz_type, biz_id)
        if key in self._records:
            return self._records[key][1]
        receipt = Receipt(
            tx_hash="0x" + hashlib.sha256(f"{biz_type}:{biz_id}:{data_hash}".encode()).hexdigest(),
            block_number=len(self._records) + 1,
            simulated=True,
            backend="local_ledger",
        )
        self._records[key] = (data_hash, receipt)
        return receipt

    def read_hash(self, biz_type: str, biz_id: int) -> str | None:
        record = self._records.get((biz_type, biz_id))
        return record[0] if record else None


class FiscoCliBackend:
    """FISCO BCOS adapter using an isolated Python 3.10 SDK subprocess."""

    requires_remote_hash = True
    simulated = False

    def __init__(
        self,
        python_exe: str,
        sdk_dir: str,
        bridge_path: str,
        rpc_url: str,
        contract: str,
        abi_path: str,
        biz_prefix: str = "",
        timeout: int = 40,
    ) -> None:
        self.python_exe = python_exe
        self.sdk_dir = sdk_dir
        self.bridge_path = bridge_path
        self.rpc_url = rpc_url
        self.contract = contract
        self.abi_path = abi_path
        self.biz_prefix = biz_prefix
        self.timeout = timeout

    def _key_type(self, biz_type: str) -> str:
        return f"{self.biz_prefix}:{biz_type}" if self.biz_prefix else biz_type

    def _run(self, args: list[str]) -> dict:
        env = os.environ.copy()
        env.update(
            {
                "FISCO_RPC": self.rpc_url,
                "FISCO_CONTRACT": self.contract,
                "FISCO_ABI": self.abi_path,
            }
        )
        completed = subprocess.run(
            [self.python_exe, self.bridge_path, *args],
            cwd=self.sdk_dir,
            capture_output=True,
            text=True,
            timeout=self.timeout,
            env=env,
        )
        if completed.returncode != 0:
            raise RuntimeError(
                f"fisco bridge failed: {completed.stderr.strip()[-300:]}"
            )
        output = completed.stdout.strip().splitlines()
        if not output:
            raise RuntimeError("fisco bridge returned empty output")
        try:
            return json.loads(output[-1])
        except json.JSONDecodeError as exc:
            raise RuntimeError(f"fisco bridge bad json: {output[-1][:200]}") from exc

    def write(self, biz_type: str, biz_id: int, data_hash: str) -> Receipt:
        payload = self._run(
            ["write", self._key_type(biz_type), str(biz_id), data_hash]
        )
        if not payload.get("exists"):
            raise RuntimeError(payload.get("error", "fisco write failed"))
        if payload.get("same") is False:
            raise RuntimeError("fisco already stores a different hash for this key")
        if "tx_hash" not in payload:
            return Receipt(
                tx_hash="already-on-chain",
                block_number=int(payload.get("block_number") or 0),
                simulated=False,
                backend="fisco",
            )
        status = str(payload.get("status"))
        if status not in {"0", "0x0"}:
            raise RuntimeError(f"fisco transaction failed: status={status}")
        return Receipt(
            tx_hash=payload["tx_hash"],
            block_number=int(payload["block_number"]),
            simulated=False,
            backend="fisco",
        )

    def read_hash(self, biz_type: str, biz_id: int) -> str | None:
        payload = self._run(["read", self._key_type(biz_type), str(biz_id)])
        return payload.get("data_hash") if payload.get("exists") else None


def build_evidence_backend() -> EvidenceBackend:
    kind = os.environ.get("PLANT_CARE_EVIDENCE_BACKEND", "local").lower()
    if kind != "fisco":
        return LocalLedger()
    required = {
        "python": os.environ.get("PLANT_CARE_FISCO_PYTHON"),
        "sdk_dir": os.environ.get("PLANT_CARE_FISCO_SDK_DIR"),
        "bridge": os.environ.get("PLANT_CARE_FISCO_BRIDGE"),
        "contract": os.environ.get("PLANT_CARE_FISCO_CONTRACT"),
        "abi": os.environ.get("PLANT_CARE_FISCO_ABI"),
    }
    missing = [key for key, value in required.items() if not value]
    if missing:
        logger.warning("FISCO backend requested but missing config: %s", missing)
        return LocalLedger()
    return FiscoCliBackend(
        python_exe=required["python"],
        sdk_dir=required["sdk_dir"],
        bridge_path=required["bridge"],
        rpc_url=os.environ.get("PLANT_CARE_FISCO_RPC", "http://127.0.0.1:8545"),
        contract=required["contract"],
        abi_path=required["abi"],
        biz_prefix=os.environ.get("PLANT_CARE_FISCO_BIZ_PREFIX", ""),
    )


RETRY_DELAYS_MINUTES = (1, 5, 30)
MAX_EVIDENCE_RETRIES = 3


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _set_failed(evidence: Evidence, exc: Exception, now: datetime) -> None:
    evidence.last_error = f"{type(exc).__name__}: {str(exc)[:200]}"
    if evidence.retry_count >= MAX_EVIDENCE_RETRIES:
        evidence.status = "manual"
        evidence.next_retry_at = None
    else:
        evidence.status = "failed"
        delay = RETRY_DELAYS_MINUTES[
            min(evidence.retry_count, len(RETRY_DELAYS_MINUTES) - 1)
        ]
        evidence.next_retry_at = now + timedelta(minutes=delay)


def _apply_receipt(
    evidence: Evidence, receipt: Receipt, now: datetime
) -> None:
    evidence.tx_hash = receipt.tx_hash
    evidence.block_number = receipt.block_number
    evidence.simulated = bool(receipt.simulated)
    evidence.status = "confirmed"
    evidence.next_retry_at = None
    evidence.last_error = None
    evidence.receipt_json = json.dumps(
        {
            "tx_hash": receipt.tx_hash,
            "block_number": receipt.block_number,
            "simulated": bool(receipt.simulated),
            "backend": receipt.backend or ("fisco" if not receipt.simulated else "local_ledger"),
            "confirmed_at": now.isoformat(),
        },
        ensure_ascii=False,
        sort_keys=True,
    )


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
    now = _now()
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
        status="pending",
        simulated=True,
        retry_count=0,
    )
    db.add(evidence)
    db.flush()
    try:
        receipt = backend.write(biz_type, biz_id, data_hash)
    except Exception as exc:  # noqa: BLE001 - evidence failure must not lose business data
        _set_failed(evidence, exc, now)
        return evidence
    _apply_receipt(evidence, receipt, now)
    return evidence


def retry_pending_evidence(
    db: Session,
    backend: EvidenceBackend,
    now: datetime | None = None,
    force: bool = False,
) -> dict[str, Any]:
    """Retry failed evidence writes; 1/5/30 minute backoff, then manual."""

    current = now or _now()
    query = select(Evidence)
    if force:
        query = query.where(Evidence.status.in_(("failed", "manual")))
    else:
        query = query.where(
            Evidence.status == "failed",
            Evidence.next_retry_at <= current,
        )
    due = list(db.scalars(query.order_by(Evidence.id)).all())
    result = {"due": len(due), "confirmed": 0, "failed": 0, "manual": 0}
    for evidence in due:
        try:
            receipt = backend.write(
                evidence.biz_type, evidence.biz_id, evidence.data_hash
            )
        except Exception as exc:  # noqa: BLE001
            evidence.retry_count += 1
            _set_failed(evidence, exc, current)
            result["manual" if evidence.status == "manual" else "failed"] += 1
            continue
        _apply_receipt(evidence, receipt, current)
        result["confirmed"] += 1
    db.flush()
    return result


def reconcile_evidence(db: Session, backend: EvidenceBackend) -> dict[str, Any]:
    """Compare stored payload hashes and confirmed remote hashes."""

    rows = list(db.scalars(select(Evidence).order_by(Evidence.id)).all())
    mismatched: list[dict[str, Any]] = []
    remote_missing = 0
    volatile_missing = 0
    for evidence in rows:
        reasons: list[str] = []
        frozen = json.loads(evidence.payload_json)
        local_hash = canonical_hash(frozen)
        if local_hash != evidence.data_hash:
            reasons.append("payload_hash_mismatch")
        remote = None
        if evidence.status == "confirmed" and not getattr(backend, "volatile", False):
            remote = backend.read_hash(evidence.biz_type, evidence.biz_id)
            if remote is None:
                if getattr(backend, "volatile", False):
                    volatile_missing += 1
                else:
                    remote_missing += 1
            elif remote != evidence.data_hash:
                reasons.append("remote_hash_mismatch")
        if reasons:
            mismatched.append(
                {
                    "biz_type": evidence.biz_type,
                    "biz_id": evidence.biz_id,
                    "reasons": reasons,
                }
            )
    return {
        "checked": len(rows),
        "mismatched_count": len(mismatched),
        "mismatched": mismatched,
        "remote_missing": remote_missing,
        "volatile_missing": volatile_missing,
        "simulated_backend": bool(getattr(backend, "simulated", True)),
    }

