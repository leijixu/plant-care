from __future__ import annotations

from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from ...auth import Identity, current_identity, require_roles
from ...evidence import EvidenceBackend, create_evidence, transfer_payload
from ...models import Plant, PlantTransfer, Site
from ...schemas import TransferCreate
from ...services.serializers import transfer_json
from ..deps import get_ledger, get_session


router = APIRouter()


@router.post(
    "/api/transfers",
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_roles("admin", "dispatcher"))],
)
def create_transfer(
    body: TransferCreate,
    identity: Identity = Depends(current_identity),
    db: Session = Depends(get_session),
    ledger: EvidenceBackend = Depends(get_ledger),
):
    plant = db.get(Plant, body.plant_id)
    if plant is None:
        raise HTTPException(404, "plant not found")
    if body.quantity > plant.quantity:
        raise HTTPException(400, "quantity exceeds plant quantity")
    current_site = db.get(Site, plant.site_id)
    if current_site is None:
        raise HTTPException(404, "site not found")

    to_site = (
        db.get(Site, body.to_site_id) if body.to_site_id is not None else None
    )
    from_site_id = (
        body.from_site_id
        if body.from_site_id is not None
        else plant.site_id
    )
    from_site = db.get(Site, from_site_id)

    if body.transfer_type == "enter":
        if to_site is None:
            to_site = current_site
        from_site_id = None
        plant.site_id = to_site.id
        plant.status = "alive"
    elif body.transfer_type in {"move", "replace"}:
        if to_site is None:
            raise HTTPException(400, "to_site_id is required")
        if from_site is None:
            raise HTTPException(404, "from site not found")
        if from_site_id != plant.site_id:
            raise HTTPException(409, "from_site_id does not match current site")
        if from_site.customer_id != to_site.customer_id:
            raise HTTPException(409, "cross-customer transfer is not allowed")
        plant.site_id = to_site.id
        plant.status = "alive"
    else:
        if body.to_site_id is not None:
            raise HTTPException(400, "exit cannot have to_site_id")
        if from_site is None:
            raise HTTPException(404, "from site not found")
        if from_site_id != plant.site_id:
            raise HTTPException(409, "from_site_id does not match current site")
        to_site = None
        plant.status = "removed"

    transfer = PlantTransfer(
        plant_id=plant.id,
        from_site_id=from_site_id,
        to_site_id=to_site.id if to_site is not None else None,
        transfer_type=body.transfer_type,
        quantity=body.quantity,
        reason=body.reason,
        operator_id=identity.id,
        occurred_at=(
            body.occurred_at.isoformat()
            if body.occurred_at is not None
            else datetime.now(timezone.utc).isoformat()
        ),
        photo_sha256=body.photo_sha256,
    )
    db.add(transfer)
    db.flush()
    evidence = create_evidence(
        db, ledger, "TRANSFER", transfer.id, transfer_payload(transfer)
    )
    db.commit()
    return {
        **transfer_json(transfer),
        "evidence_id": evidence.id,
        "tx_hash": evidence.tx_hash,
    }


@router.get(
    "/api/transfers",
    dependencies=[
        Depends(require_roles("admin", "dispatcher", "customer"))
    ],
)
def list_transfers(
    plant_id: int | None = None,
    identity: Identity = Depends(current_identity),
    db: Session = Depends(get_session),
):
    query = select(PlantTransfer).order_by(PlantTransfer.id.desc())
    if plant_id is not None:
        query = query.where(PlantTransfer.plant_id == plant_id)
    if identity.role == "customer":
        query = (
            query.join(Plant, Plant.id == PlantTransfer.plant_id)
            .join(Site, Site.id == Plant.site_id)
            .where(Site.customer_id == identity.customer_id)
        )
    return [transfer_json(transfer) for transfer in db.scalars(query).all()]
