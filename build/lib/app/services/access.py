from __future__ import annotations

from fastapi import HTTPException
from sqlalchemy.orm import Session

from ..auth import Identity, require_customer_access
from ..models import MaintenanceTask, Plant, PlantTransfer, Settlement, Site, WorkOrder


def require_evidence_scope(
    db: Session, identity: Identity, biz_type: str, biz_id: int
) -> None:
    if identity.role != "customer":
        return
    if biz_type == "WORK_ORDER":
        order = db.get(WorkOrder, biz_id)
        task = db.get(MaintenanceTask, order.task_id) if order else None
        plant = db.get(Plant, task.plant_id) if task else None
        site = db.get(Site, plant.site_id) if plant else None
    elif biz_type == "TRANSFER":
        transfer = db.get(PlantTransfer, biz_id)
        plant = db.get(Plant, transfer.plant_id) if transfer else None
        site = db.get(Site, plant.site_id) if plant else None
    elif biz_type == "SETTLEMENT":
        settlement = db.get(Settlement, biz_id)
        site = None
        if settlement is None:
            raise HTTPException(404, "settlement not found")
        require_customer_access(identity, settlement.customer_id)
        return
    else:
        raise HTTPException(403, "customer cannot inspect this evidence")
    if site is None:
        raise HTTPException(404, "evidence scope not found")
    require_customer_access(identity, site.customer_id)


def order_for_identity(
    db: Session, identity: Identity, order_id: int
) -> WorkOrder:
    order = db.get(WorkOrder, order_id)
    if order is None:
        raise HTTPException(404, "work order not found")
    if identity.role in {"admin", "dispatcher"}:
        return order
    if identity.role == "worker":
        if order.worker_id != identity.id:
            raise HTTPException(403, "work order is not assigned to you")
        return order
    if identity.role == "customer":
        task = db.get(MaintenanceTask, order.task_id)
        plant = db.get(Plant, task.plant_id) if task else None
        site = db.get(Site, plant.site_id) if plant else None
        if site is None:
            raise HTTPException(404, "work order not found")
        require_customer_access(identity, site.customer_id)
        return order
    raise HTTPException(403, "role is not allowed")
