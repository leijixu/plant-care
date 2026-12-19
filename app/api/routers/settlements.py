from __future__ import annotations

from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ...auth import Identity, current_identity, require_roles
from ...evidence import EvidenceBackend, create_evidence, settlement_payload
from ...models import Customer, MaintenanceTask, Plant, Settlement, Site
from ...schemas import SettlementCreate
from ...services.serializers import settlement_json
from ..deps import get_ledger, get_session


router = APIRouter()


@router.post(
    "/api/settlements",
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_roles("admin", "dispatcher"))],
)
def create_settlement(
    body: SettlementCreate,
    db: Session = Depends(get_session),
    ledger: EvidenceBackend = Depends(get_ledger),
):
    if body.period_start > body.period_end:
        raise HTTPException(400, "period_start must not be after period_end")
    if db.get(Customer, body.customer_id) is None:
        raise HTTPException(404, "customer not found")
    task_count = (
        db.scalar(
            select(func.count())
            .select_from(MaintenanceTask)
            .join(Plant, Plant.id == MaintenanceTask.plant_id)
            .join(Site, Site.id == Plant.site_id)
            .where(
                Site.customer_id == body.customer_id,
                MaintenanceTask.plan_date >= body.period_start,
                MaintenanceTask.plan_date <= body.period_end,
            )
        )
        or 0
    )
    settlement = Settlement(
        customer_id=body.customer_id,
        period_start=body.period_start,
        period_end=body.period_end,
        amount=body.amount,
        task_count=task_count,
        status="draft",
    )
    db.add(settlement)
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "settlement period already exists") from None
    evidence = create_evidence(
        db, ledger, "SETTLEMENT", settlement.id, settlement_payload(settlement)
    )
    db.commit()
    return {
        **settlement_json(settlement),
        "evidence_id": evidence.id,
        "tx_hash": evidence.tx_hash,
    }


@router.get(
    "/api/settlements",
    dependencies=[
        Depends(require_roles("admin", "dispatcher", "customer"))
    ],
)
def list_settlements(
    identity: Identity = Depends(current_identity),
    db: Session = Depends(get_session),
):
    query = select(Settlement).order_by(Settlement.id.desc())
    if identity.role == "customer":
        query = query.where(Settlement.customer_id == identity.customer_id)
    return [
        settlement_json(settlement)
        for settlement in db.scalars(query).all()
    ]


@router.put(
    "/api/settlements/{settlement_id}/confirm",
    dependencies=[Depends(require_roles("admin", "dispatcher"))],
)
def confirm_settlement(
    settlement_id: int,
    db: Session = Depends(get_session),
):
    settlement = db.get(Settlement, settlement_id)
    if settlement is None:
        raise HTTPException(404, "settlement not found")
    if settlement.status != "draft":
        raise HTTPException(409, "only draft settlements can be confirmed")
    settlement.status = "confirmed"
    settlement.confirmed_at = datetime.now(timezone.utc)
    db.commit()
    return settlement_json(settlement)
