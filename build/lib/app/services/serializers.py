from __future__ import annotations

from ..models import (
    DiseaseKb,
    MaintenancePlan,
    Plant,
    PlantTransfer,
    Settlement,
    Site,
    User,
    WorkPhoto,
)


def user_json(user: User) -> dict:
    return {
        "id": user.id,
        "username": user.username,
        "role": user.role,
        "customer_id": user.customer_id,
    }


def site_json(site: Site) -> dict:
    return {
        "id": site.id,
        "customer_id": site.customer_id,
        "name": site.name,
        "assignee_id": site.assignee_id,
    }


def plant_json(plant: Plant) -> dict:
    return {
        "id": plant.id,
        "site_id": plant.site_id,
        "species": plant.species,
        "quantity": plant.quantity,
        "status": plant.status,
        "entry_date": (
            plant.entry_date.isoformat() if plant.entry_date else None
        ),
        "position": plant.position,
    }


def plan_json(plan: MaintenancePlan) -> dict:
    return {
        "id": plan.id,
        "species": plan.species,
        "operation": plan.operation,
        "cycle_days": plan.cycle_days,
        "effective_from": plan.effective_from.isoformat(),
        "active": plan.active,
        # 编辑页需要回显作业标准；缺了它，PUT 会把 standard 覆盖成空串。
        "standard": plan.standard,
    }


def photo_json(photo: WorkPhoto) -> dict:
    return {
        "id": photo.id,
        "order_id": photo.order_id,
        "original_name": photo.original_name,
        "size": photo.size,
        "mime_type": photo.mime_type,
        "sha256": photo.sha256,
    }


def transfer_json(transfer: PlantTransfer) -> dict:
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


def settlement_json(settlement: Settlement) -> dict:
    return {
        "id": settlement.id,
        "customer_id": settlement.customer_id,
        "period_start": settlement.period_start.isoformat(),
        "period_end": settlement.period_end.isoformat(),
        "amount": float(settlement.amount),
        "task_count": settlement.task_count,
        "status": settlement.status,
        "confirmed_at": (
            settlement.confirmed_at.isoformat()
            if settlement.confirmed_at is not None
            else None
        ),
    }


def disease_json(disease: DiseaseKb) -> dict:
    return {
        "id": disease.id,
        "species": disease.species,
        "name": disease.name,
        "symptom": disease.symptom,
        "cause": disease.cause,
        "treatment": disease.treatment,
        "status": disease.status,
        "version": disease.version,
    }
