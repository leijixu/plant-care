from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ...auth import Identity, current_identity, require_roles
from ...models import Customer, Site, User
from ...schemas import CustomerCreate, CustomerUpdate
from ..deps import get_session


router = APIRouter()


@router.post(
    "/api/customers",
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_roles("admin"))],
)
def create_customer(body: CustomerCreate, db: Session = Depends(get_session)):
    customer = Customer(name=body.name)
    db.add(customer)
    db.commit()
    db.refresh(customer)
    return {"id": customer.id, "name": customer.name}


@router.put(
    "/api/customers/{customer_id}",
    dependencies=[Depends(require_roles("admin"))],
)
def update_customer(
    customer_id: int,
    body: CustomerUpdate,
    db: Session = Depends(get_session),
):
    customer = db.get(Customer, customer_id)
    if customer is None:
        raise HTTPException(404, "customer not found")
    customer.name = body.name
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "customer name already exists")
    db.refresh(customer)
    return {"id": customer.id, "name": customer.name}


@router.delete(
    "/api/customers/{customer_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[Depends(require_roles("admin"))],
)
def delete_customer(
    customer_id: int,
    db: Session = Depends(get_session),
):
    customer = db.get(Customer, customer_id)
    if customer is None:
        raise HTTPException(404, "customer not found")
    if db.scalar(
        select(func.count()).select_from(Site).where(
            Site.customer_id == customer_id
        )
    ):
        raise HTTPException(409, "customer has sites, delete them first")
    if db.scalar(
        select(func.count()).select_from(User).where(
            User.customer_id == customer_id
        )
    ):
        raise HTTPException(409, "customer has users, delete them first")
    db.delete(customer)
    db.commit()
    return None


@router.get(
    "/api/customers",
    dependencies=[Depends(require_roles("admin", "dispatcher"))],
)
def list_customers(
    identity: Identity = Depends(current_identity),
    db: Session = Depends(get_session),
):
    query = select(Customer).order_by(Customer.id)
    if identity.role == "dispatcher":
        query = query.join(Site, Site.customer_id == Customer.id).distinct()
    return [
        {"id": customer.id, "name": customer.name}
        for customer in db.scalars(query).all()
    ]
