from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ...auth import Identity, current_identity, require_customer_access, require_roles
from ...models import Customer, Plant, Site
from ...schemas import SiteCreate, SiteUpdate
from ...services.serializers import site_json
from ..deps import get_session


router = APIRouter()


@router.post(
    "/api/sites",
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_roles("admin", "dispatcher"))],
)
def create_site(
    body: SiteCreate,
    identity: Identity = Depends(current_identity),
    db: Session = Depends(get_session),
):
    require_customer_access(identity, body.customer_id)
    if db.get(Customer, body.customer_id) is None:
        raise HTTPException(404, "customer not found")
    site = Site(**body.model_dump())
    db.add(site)
    db.commit()
    db.refresh(site)
    return {"id": site.id, "customer_id": site.customer_id, "name": site.name}


@router.put(
    "/api/sites/{site_id}",
    dependencies=[Depends(require_roles("admin", "dispatcher"))],
)
def update_site(
    site_id: int,
    body: SiteUpdate,
    identity: Identity = Depends(current_identity),
    db: Session = Depends(get_session),
):
    site = db.get(Site, site_id)
    if site is None:
        raise HTTPException(404, "site not found")
    require_customer_access(identity, site.customer_id)
    require_customer_access(identity, body.customer_id)
    if db.get(Customer, body.customer_id) is None:
        raise HTTPException(404, "customer not found")
    for key, value in body.model_dump().items():
        setattr(site, key, value)
    db.commit()
    db.refresh(site)
    return site_json(site)


@router.delete(
    "/api/sites/{site_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[Depends(require_roles("admin", "dispatcher"))],
)
def delete_site(
    site_id: int,
    identity: Identity = Depends(current_identity),
    db: Session = Depends(get_session),
):
    site = db.get(Site, site_id)
    if site is None:
        raise HTTPException(404, "site not found")
    require_customer_access(identity, site.customer_id)
    if db.scalar(
        select(func.count()).select_from(Plant).where(
            Plant.site_id == site_id
        )
    ):
        raise HTTPException(409, "site has plants, delete them first")
    db.delete(site)
    db.commit()
    return None


@router.get(
    "/api/sites",
    dependencies=[Depends(require_roles("admin", "dispatcher", "customer"))],
)
def list_sites(
    identity: Identity = Depends(current_identity),
    db: Session = Depends(get_session),
):
    query = select(Site).order_by(Site.id)
    if identity.role == "customer":
        query = query.where(Site.customer_id == identity.customer_id)
    return [site_json(site) for site in db.scalars(query).all()]
