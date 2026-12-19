from __future__ import annotations

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..auth import Identity
from ..models import Customer, MaintenanceTask, Plant, Site


def _percent(part: int, total: int) -> float:
    return round(part / total * 100, 2) if total else 0.0


def summary_for(db: Session, identity: Identity) -> dict:
    customer_id = identity.customer_id if identity.role == "customer" else None
    if identity.role == "customer":
        customer_count = 1 if customer_id is not None else 0
        site_count = (
            db.scalar(
                select(func.count())
                .select_from(Site)
                .where(Site.customer_id == customer_id)
            )
            or 0
        )
        plant_total = (
            db.scalar(
                select(func.coalesce(func.sum(Plant.quantity), 0))
                .join(Site, Site.id == Plant.site_id)
                .where(Site.customer_id == customer_id)
            )
            or 0
        )
        plant_alive = (
            db.scalar(
                select(func.coalesce(func.sum(Plant.quantity), 0))
                .join(Site, Site.id == Plant.site_id)
                .where(
                    Site.customer_id == customer_id,
                    Plant.status == "alive",
                )
            )
            or 0
        )
        task_total = (
            db.scalar(
                select(func.count())
                .select_from(MaintenanceTask)
                .join(Plant, Plant.id == MaintenanceTask.plant_id)
                .join(Site, Site.id == Plant.site_id)
                .where(Site.customer_id == customer_id)
            )
            or 0
        )
        task_completed = (
            db.scalar(
                select(func.count())
                .select_from(MaintenanceTask)
                .join(Plant, Plant.id == MaintenanceTask.plant_id)
                .join(Site, Site.id == Plant.site_id)
                .where(
                    Site.customer_id == customer_id,
                    MaintenanceTask.status == "completed",
                )
            )
            or 0
        )
    else:
        customer_count = (
            db.scalar(select(func.count()).select_from(Customer)) or 0
        )
        site_count = db.scalar(select(func.count()).select_from(Site)) or 0
        plant_total = (
            db.scalar(
                select(func.coalesce(func.sum(Plant.quantity), 0))
            )
            or 0
        )
        plant_alive = (
            db.scalar(
                select(func.coalesce(func.sum(Plant.quantity), 0)).where(
                    Plant.status == "alive"
                )
            )
            or 0
        )
        task_total = (
            db.scalar(select(func.count()).select_from(MaintenanceTask)) or 0
        )
        task_completed = (
            db.scalar(
                select(func.count())
                .select_from(MaintenanceTask)
                .where(MaintenanceTask.status == "completed")
            )
            or 0
        )

    return {
        "customer_count": int(customer_count),
        "site_count": int(site_count),
        "task_completion_rate": _percent(int(task_completed), int(task_total)),
        "plant_survival_rate": _percent(int(plant_alive), int(plant_total)),
        "task_total": int(task_total),
        "task_completed": int(task_completed),
        "plant_total": int(plant_total),
        "plant_alive": int(plant_alive),
    }
