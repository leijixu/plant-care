from __future__ import annotations

from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from ...auth import Identity, current_identity, require_roles
from ...models import MaintenanceTask, Plant, Site, TaskAssignmentLog, User
from ...schemas import TaskDispatch, TaskGenerate
from ...scheduling import generate_due_tasks, mark_overdue_tasks
from ..deps import get_session


router = APIRouter()


@router.post(
    "/api/tasks/generate",
    dependencies=[Depends(require_roles("admin", "dispatcher"))],
)
def generate_tasks(
    body: TaskGenerate,
    db: Session = Depends(get_session),
):
    target = body.target_date or datetime.now().date()
    created, advanced = generate_due_tasks(db, target)
    return {
        "target_date": target.isoformat(),
        "created": created,
        "advanced": advanced,
    }


@router.post(
    "/api/tasks/overdue",
    dependencies=[Depends(require_roles("admin", "dispatcher"))],
)
def mark_overdue(
    db: Session = Depends(get_session),
):
    today = datetime.now().date()
    marked = mark_overdue_tasks(db, today)
    return {"target_date": today.isoformat(), "marked": marked}


@router.get(
    "/api/tasks",
    dependencies=[
        Depends(require_roles("admin", "dispatcher", "worker", "customer"))
    ],
)
def list_tasks(
    identity: Identity = Depends(current_identity),
    db: Session = Depends(get_session),
):
    query = select(MaintenanceTask).order_by(
        MaintenanceTask.plan_date, MaintenanceTask.id
    )
    if identity.role == "worker":
        query = query.where(MaintenanceTask.assignee_id == identity.id)
    elif identity.role == "customer":
        query = (
            query.join(Plant, Plant.id == MaintenanceTask.plant_id)
            .join(Site, Site.id == Plant.site_id)
            .where(Site.customer_id == identity.customer_id)
        )
    tasks = db.scalars(query).all()
    plant_ids = {task.plant_id for task in tasks}
    species_by_plant = {
        plant.id: plant.species
        for plant in db.scalars(
            select(Plant).where(Plant.id.in_(plant_ids))
        ).all()
    }
    return [
        {
            "id": task.id,
            "plant_id": task.plant_id,
            "species": species_by_plant.get(task.plant_id, ""),
            "plan_date": task.plan_date.isoformat(),
            "assignee_id": task.assignee_id,
            "operation": task.operation,
            "status": task.status,
            "rework_of_task_id": task.rework_of_task_id,
        }
        for task in tasks
    ]


@router.put(
    "/api/tasks/{task_id}/dispatch",
    dependencies=[Depends(require_roles("admin", "dispatcher"))],
)
def dispatch_task(
    task_id: int,
    body: TaskDispatch,
    identity: Identity = Depends(require_roles("admin", "dispatcher")),
    db: Session = Depends(get_session),
):
    task = db.get(MaintenanceTask, task_id)
    if task is None:
        raise HTTPException(404, "task not found")
    if task.status not in {"pending", "overdue"}:
        raise HTTPException(409, "only pending or overdue tasks can be reassigned")
    assignee = db.get(User, body.assignee_id)
    if assignee is None or assignee.role != "worker" or not assignee.active:
        raise HTTPException(400, "assignee must be an active worker")
    previous = task.assignee_id
    task.assignee_id = assignee.id
    db.add(
        TaskAssignmentLog(
            task_id=task.id,
            from_user_id=previous,
            to_user_id=assignee.id,
            changed_by=identity.id,
        )
    )
    db.commit()
    return {
        "id": task.id,
        "assignee_id": task.assignee_id,
        "previous_assignee_id": previous,
    }
