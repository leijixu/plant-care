from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from ...auth import Identity, current_identity, verify_password
from ...models import User
from ...schemas import LoginRequest
from ...services.serializers import user_json
from ..deps import get_session


router = APIRouter()


@router.get("/api/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@router.post("/api/auth/login")
def login(request: Request, body: LoginRequest, db: Session = Depends(get_session)):
    user = db.scalar(select(User).where(User.username == body.username))
    if user is None or not user.active or not verify_password(
        body.password, user.password_hash
    ):
        raise HTTPException(401, "invalid username or password")
    token = request.app.state.token_codec.issue(user.id)
    return {
        "access_token": token,
        "token_type": "bearer",
        "user": user_json(user),
    }


@router.get("/api/auth/me")
def me(identity: Identity = Depends(current_identity)):
    return identity.__dict__
