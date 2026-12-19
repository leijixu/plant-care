from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ...auth import Identity, hash_password, require_roles
from ...models import Customer, User
from ...schemas import UserCreate
from ...services.serializers import user_json
from ..deps import get_session


router = APIRouter()


@router.post("/api/users", status_code=status.HTTP_201_CREATED)
def create_user(
    body: UserCreate,
    _: Identity = Depends(require_roles("admin")),
    db: Session = Depends(get_session),
):
    if body.customer_id is not None and db.get(Customer, body.customer_id) is None:
        raise HTTPException(404, "customer not found")
    if body.role == "customer" and body.customer_id is None:
        raise HTTPException(400, "customer account requires customer_id")
    if body.role != "customer" and body.customer_id is not None:
        raise HTTPException(400, "only customer accounts bind to a customer")
    user = User(
        username=body.username,
        password_hash=hash_password(body.password),
        role=body.role,
        customer_id=body.customer_id,
    )
    db.add(user)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "username already exists") from None
    db.refresh(user)
    return user_json(user)


@router.get(
    "/api/users",
    dependencies=[Depends(require_roles("admin", "dispatcher"))],
)
def list_users(
    role: str | None = None,
    db: Session = Depends(get_session),
):
    query = select(User).order_by(User.id)
    if role:
        query = query.where(User.role == role)
    return [
        {**user_json(user), "active": user.active}
        for user in db.scalars(query).all()
    ]
