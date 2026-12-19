from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from ...auth import Identity, current_identity, require_roles
from ...services.statistics import summary_for
from ..deps import get_session


router = APIRouter()


@router.get(
    "/api/statistics/summary",
    dependencies=[
        Depends(require_roles("admin", "dispatcher", "customer"))
    ],
)
def statistics_summary(
    identity: Identity = Depends(current_identity),
    db: Session = Depends(get_session),
):
    return summary_for(db, identity)
