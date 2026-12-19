from __future__ import annotations

from fastapi import APIRouter

from . import (
    auth,
    customers,
    disease,
    evidence,
    photos,
    plans,
    plants,
    settlements,
    sites,
    statistics,
    tasks,
    testing,
    transfers,
    users,
    work_orders,
)


api_routers: list[APIRouter] = [
    auth.router,
    users.router,
    customers.router,
    sites.router,
    plants.router,
    transfers.router,
    settlements.router,
    plans.router,
    tasks.router,
    work_orders.router,
    photos.router,
    statistics.router,
    disease.router,
    evidence.router,
]
test_router = testing.router
