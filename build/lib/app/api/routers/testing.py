from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from ...auth import require_roles
from ...models import WorkOrder
from ..deps import get_session


# 仅在 create_app(enable_test_routes=True) 时挂载，用于演示篡改后校验失败。
router = APIRouter()


@router.put(
    "/api/_test/work-orders/{order_id}/remark",
    dependencies=[Depends(require_roles("admin"))],
)
def mutate_remark(
    order_id: int,
    remark: str,
    db: Session = Depends(get_session),
):
    order = db.get(WorkOrder, order_id)
    if order is None:
        raise HTTPException(404, "work order not found")
    order.remark = remark
    db.commit()
    return {"id": order.id, "remark": order.remark}
