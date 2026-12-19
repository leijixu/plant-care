from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import delete, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ...auth import require_roles
from ...models import MaintenancePlan, MaintenanceTask, Plant, PlanItem, User
from ...schemas import PlanApply, PlanCreate, PlanUpdate
from ...services.serializers import plan_json
from ..deps import get_session


router = APIRouter()


@router.post(
    "/api/plans",
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_roles("admin", "dispatcher"))],
)
def create_plan(
    body: PlanCreate,
    db: Session = Depends(get_session),
):
    plan = MaintenancePlan(**body.model_dump())
    db.add(plan)
    db.commit()
    db.refresh(plan)
    return {"id": plan.id, "species": plan.species, "operation": plan.operation}


@router.put(
    "/api/plans/{plan_id}",
    dependencies=[Depends(require_roles("admin", "dispatcher"))],
)
def update_plan(
    plan_id: int,
    body: PlanUpdate,
    db: Session = Depends(get_session),
):
    plan = db.get(MaintenancePlan, plan_id)
    if plan is None:
        raise HTTPException(404, "plan not found")
    for key, value in body.model_dump().items():
        setattr(plan, key, value)
    db.commit()
    db.refresh(plan)
    return plan_json(plan)


@router.delete(
    "/api/plans/{plan_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[Depends(require_roles("admin", "dispatcher"))],
)
def delete_plan(
    plan_id: int,
    db: Session = Depends(get_session),
):
    plan = db.get(MaintenancePlan, plan_id)
    if plan is None:
        raise HTTPException(404, "plan not found")
    item_ids = db.scalars(
        select(PlanItem.id).where(PlanItem.plan_id == plan_id)
    ).all()
    if item_ids and db.scalar(
        select(func.count())
        .select_from(MaintenanceTask)
        .where(MaintenanceTask.plan_item_id.in_(item_ids))
    ):
        raise HTTPException(
            409, "plan already generated tasks, disable it instead"
        )
    if item_ids:
        db.execute(
            delete(PlanItem).where(PlanItem.plan_id == plan_id)
        )
    db.delete(plan)
    db.commit()
    return None


@router.get(
    "/api/plans",
    dependencies=[Depends(require_roles("admin", "dispatcher"))],
)
def list_plans(db: Session = Depends(get_session)):
    plans = db.scalars(select(MaintenancePlan).order_by(MaintenancePlan.id)).all()
    return [plan_json(plan) for plan in plans]


@router.post(
    "/api/plans/{plan_id}/apply",
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_roles("admin", "dispatcher"))],
)
def apply_plan(
    plan_id: int,
    body: PlanApply,
    db: Session = Depends(get_session),
):
    plan = db.get(MaintenancePlan, plan_id)
    if plan is None:
        raise HTTPException(404, "plan not found")
    plant = db.get(Plant, body.plant_id)
    if plant is None:
        raise HTTPException(404, "plant not found")
    if plant.species != plan.species:
        raise HTTPException(409, "plant species does not match plan")
    assignee = db.get(User, body.assignee_id)
    if assignee is None or assignee.role != "worker" or not assignee.active:
        raise HTTPException(400, "assignee must be an active worker")
    if body.start_date < plan.effective_from:
        raise HTTPException(400, "start_date is before plan effective date")
    item = PlanItem(
        plan_id=plan.id,
        plant_id=plant.id,
        assignee_id=assignee.id,
        next_date=body.start_date,
    )
    db.add(item)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "plan already applied to this plant") from None
    db.refresh(item)
    return {"id": item.id, "next_date": item.next_date.isoformat()}
