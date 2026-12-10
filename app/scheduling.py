from __future__ import annotations

from datetime import date, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from .models import MaintenancePlan, MaintenanceTask, PlanItem, Plant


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
