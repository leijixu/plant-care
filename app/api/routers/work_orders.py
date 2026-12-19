from __future__ import annotations

from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ...auth import Identity, current_identity, require_roles
from ...evidence import (
    EvidenceBackend,
    acceptance_payload,
    create_evidence,
    order_payload,
)
from ...models import (
    Acceptance,
    DiseaseKb,
    MaintenanceTask,
    Plant,
    Site,
    WorkOrder,
)
from ...schemas import AcceptanceCreate, WorkOrderCreate
from ...scheduling import create_rework_task
from ..deps import get_ledger, get_session


router = APIRouter()


@router.get(
    "/api/work-orders",
    dependencies=[
        Depends(require_roles("admin", "dispatcher", "worker", "customer"))
    ],
)
def list_work_orders(
    identity: Identity = Depends(current_identity),
    db: Session = Depends(get_session),
):
    query = select(WorkOrder).order_by(WorkOrder.id.desc())
    if identity.role == "worker":
        query = query.where(WorkOrder.worker_id == identity.id)
    elif identity.role == "customer":
        query = (
            query.join(
                MaintenanceTask,
                MaintenanceTask.id == WorkOrder.task_id,
            )
            .join(Plant, Plant.id == MaintenanceTask.plant_id)
            .join(Site, Site.id == Plant.site_id)
            .where(Site.customer_id == identity.customer_id)
        )
    return [
        {
            "id": order.id,
            "task_id": order.task_id,
            "worker_id": order.worker_id,
            "work_time": order.work_time,
            "operation": order.operation,
            "dosage": order.dosage,
            "remark": order.remark,
            "status": order.status,
            "disease_id": order.disease_id,
        }
        for order in db.scalars(query).all()
    ]


@router.post(
    "/api/work-orders",
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_roles("worker"))],
)
def submit_order(
    body: WorkOrderCreate,
    identity: Identity = Depends(current_identity),
    db: Session = Depends(get_session),
    ledger: EvidenceBackend = Depends(get_ledger),
):
    task = db.get(MaintenanceTask, body.task_id)
    if task is None:
        raise HTTPException(404, "task not found")
    if task.assignee_id != identity.id:
        raise HTTPException(403, "task is not assigned to you")
    if task.status not in {"pending", "overdue"}:
        raise HTTPException(409, "task is not pending or overdue")
    if body.disease_id is not None:
        disease = db.get(DiseaseKb, body.disease_id)
        if disease is None or disease.status != "enabled":
            raise HTTPException(404, "disease entry not found or disabled")
        plant = db.get(Plant, task.plant_id)
        if plant is None or disease.species != plant.species:
            raise HTTPException(400, "disease species does not match plant")
    order = WorkOrder(
        **body.model_dump(exclude={"work_time", "worker_id"}),
        worker_id=identity.id,
        work_time=body.work_time.isoformat(),
    )
    task.status = "submitted"
    db.add(order)
    db.flush()
    evidence = create_evidence(db, ledger, "WORK_ORDER", order.id, order_payload(order))
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "task already submitted") from None
    return {
        "id": order.id,
        "status": order.status,
        "disease_id": order.disease_id,
        "evidence_id": evidence.id,
        "tx_hash": evidence.tx_hash,
    }


@router.post(
    "/api/work-orders/{order_id}/accept",
    dependencies=[Depends(require_roles("admin", "dispatcher"))],
)
def accept_order(
    order_id: int,
    body: AcceptanceCreate,
    identity: Identity = Depends(require_roles("admin", "dispatcher")),
    db: Session = Depends(get_session),
    ledger: EvidenceBackend = Depends(get_ledger),
):
    order = db.get(WorkOrder, order_id)
    if order is None:
        raise HTTPException(404, "work order not found")
    if order.status != "submitted":
        raise HTTPException(409, "work order already reviewed")
    acceptance = Acceptance(
        order_id=order.id,
        **body.model_dump(exclude={"checker_id"}),
        checker_id=identity.id,
        check_time=datetime.now(timezone.utc).isoformat(),
    )
    order.status = body.result
    task = db.get(MaintenanceTask, order.task_id)
    if task is None:
        raise HTTPException(404, "task not found")
    rework = None
    if body.result == "passed":
        task.status = "completed"
    else:
        task.status = "rejected"
    db.add(acceptance)
    db.flush()
    if body.result == "rejected":
        try:
            rework = create_rework_task(
                db, task, datetime.now().date()
            )
        except ValueError:
            db.rollback()
            raise HTTPException(409, "no free rework date within 30 days") from None
    evidence = create_evidence(
        db,
        ledger,
        "ACCEPTANCE",
        acceptance.id,
        acceptance_payload(acceptance),
    )
    db.commit()
    return {
        "id": acceptance.id,
        "result": acceptance.result,
        "evidence_id": evidence.id,
        "tx_hash": evidence.tx_hash,
        "rework_task_id": rework.id if rework is not None else None,
        "rework_plan_date": (
            rework.plan_date.isoformat() if rework is not None else None
        ),
    }
