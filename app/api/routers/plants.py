from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ...auth import Identity, current_identity, require_customer_access, require_roles
from ...models import MaintenanceTask, Plant, PlanItem, PlantTransfer, Site
from ...schemas import PlantCreate, PlantStatusUpdate, PlantUpdate
from ...services.serializers import plant_json
from ..deps import get_session


router = APIRouter()


@router.post(
    "/api/plants",
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_roles("admin", "dispatcher"))],
)
def create_plant(
    body: PlantCreate,
    identity: Identity = Depends(current_identity),
    db: Session = Depends(get_session),
):
    site = db.get(Site, body.site_id)
    if site is None:
        raise HTTPException(404, "site not found")
    require_customer_access(identity, site.customer_id)
    plant = Plant(**body.model_dump())
    db.add(plant)
    db.commit()
    db.refresh(plant)
    return plant_json(plant)


@router.put(
    "/api/plants/{plant_id}",
    dependencies=[Depends(require_roles("admin", "dispatcher"))],
)
def update_plant(
    plant_id: int,
    body: PlantUpdate,
    identity: Identity = Depends(current_identity),
    db: Session = Depends(get_session),
):
    plant = db.get(Plant, plant_id)
    if plant is None:
        raise HTTPException(404, "plant not found")
    old_site = db.get(Site, plant.site_id)
    require_customer_access(identity, old_site.customer_id)
    new_site = db.get(Site, body.site_id)
    if new_site is None:
        raise HTTPException(404, "site not found")
    require_customer_access(identity, new_site.customer_id)
    for key, value in body.model_dump().items():
        setattr(plant, key, value)
    db.commit()
    db.refresh(plant)
    return plant_json(plant)


@router.delete(
    "/api/plants/{plant_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[Depends(require_roles("admin", "dispatcher"))],
)
def delete_plant(
    plant_id: int,
    identity: Identity = Depends(current_identity),
    db: Session = Depends(get_session),
):
    plant = db.get(Plant, plant_id)
    if plant is None:
        raise HTTPException(404, "plant not found")
    site = db.get(Site, plant.site_id)
    require_customer_access(identity, site.customer_id)
    for model in (PlanItem, MaintenanceTask, PlantTransfer):
        if db.scalar(
            select(func.count()).select_from(model).where(
                model.plant_id == plant_id
            )
        ):
            raise HTTPException(
                409, "plant has plans/tasks/transfers, cannot delete"
            )
    db.delete(plant)
    db.commit()
    return None


@router.get(
    "/api/plants",
    dependencies=[
        Depends(require_roles("admin", "dispatcher", "worker", "customer"))
    ],
)
def list_plants(
    identity: Identity = Depends(current_identity),
    db: Session = Depends(get_session),
):
    query = select(Plant).order_by(Plant.id)
    if identity.role == "customer":
        query = query.join(Site, Site.id == Plant.site_id).where(
            Site.customer_id == identity.customer_id
        )
    elif identity.role == "worker":
        query = query.join(Site, Site.id == Plant.site_id).where(
            Site.assignee_id == identity.id
        )
    return [plant_json(plant) for plant in db.scalars(query).all()]


@router.put(
    "/api/plants/{plant_id}/status",
    dependencies=[Depends(require_roles("admin", "dispatcher"))],
)
def update_plant_status(
    plant_id: int,
    body: PlantStatusUpdate,
    identity: Identity = Depends(current_identity),
    db: Session = Depends(get_session),
):
    plant = db.get(Plant, plant_id)
    if plant is None:
        raise HTTPException(404, "plant not found")
    site = db.get(Site, plant.site_id)
    if site is None:
        raise HTTPException(404, "site not found")
    require_customer_access(identity, site.customer_id)
    plant.status = body.status
    db.commit()
    return {"id": plant.id, "status": plant.status}
