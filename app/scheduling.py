from __future__ import annotations

from datetime import date, timedelta

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from .models import MaintenancePlan, MaintenanceTask, PlanItem, Plant


def mark_overdue_tasks(db: Session, target_date: date) -> int:
    result = db.execute(
        update(MaintenanceTask)
        .where(
            MaintenanceTask.status == "pending",
            MaintenanceTask.plan_date < target_date,
        )
        .values(status="overdue")
    )
    db.commit()
    return int(result.rowcount or 0)


def create_rework_task(
    db: Session, task: MaintenanceTask, today: date
) -> MaintenanceTask:
    candidate = max(today, task.plan_date + timedelta(days=1))
    for _ in range(30):
        existing = db.scalar(
            select(MaintenanceTask).where(
                MaintenanceTask.plan_item_id == task.plan_item_id,
                MaintenanceTask.plant_id == task.plant_id,
                MaintenanceTask.plan_date == candidate,
            )
        )
        if existing is None:
            break
        candidate += timedelta(days=1)
    else:
        raise ValueError("no free rework date within 30 days")

    rework = MaintenanceTask(
        plan_item_id=task.plan_item_id,
        plant_id=task.plant_id,
        plan_date=candidate,
        assignee_id=task.assignee_id,
        operation=task.operation,
        status="pending",
        rework_of_task_id=task.id,
    )
    db.add(rework)
    db.flush()
    return rework


def generate_due_tasks(db: Session, target_date: date) -> tuple[int, int]:
    """Create due tasks once and advance each plan item to its next due date.

    Returns ``(created, advanced)``. Calling the function repeatedly for the
    same target date is safe because a unique constraint backs each insert.
    """

    items = db.scalars(
        select(PlanItem).where(
            PlanItem.active.is_(True),
            PlanItem.next_date <= target_date,
        )
    ).all()
    items.sort(key=lambda item: item.id or 0)
    created = 0
    advanced = 0
    for item in items:
        plan = db.get(MaintenancePlan, item.plan_id)
        plant = db.get(Plant, item.plant_id)
        if (
            plan is None
            or plant is None
            or not plan.active
            or plan.effective_from > target_date
            or plant.species != plan.species
        ):
            continue

        existing = db.scalar(
            select(MaintenanceTask).where(
                MaintenanceTask.plan_item_id == item.id,
                MaintenanceTask.plant_id == item.plant_id,
                MaintenanceTask.plan_date == target_date,
            )
        )
        if existing is None:
            db.add(
                MaintenanceTask(
                    plan_item_id=item.id,
                    plant_id=item.plant_id,
                    plan_date=target_date,
                    assignee_id=item.assignee_id,
                    operation=plan.operation,
                )
            )
            created += 1

        while item.next_date <= target_date:
            item.next_date += timedelta(days=plan.cycle_days)
        advanced += 1
    db.commit()
    return created, advanced
