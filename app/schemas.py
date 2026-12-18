from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal

from pydantic import BaseModel, Field


class LoginRequest(BaseModel):
    username: str = Field(min_length=1, max_length=64)
    password: str = Field(min_length=1, max_length=128)


class UserCreate(BaseModel):
    username: str = Field(min_length=1, max_length=64)
    password: str = Field(min_length=8, max_length=128)
    role: str = Field(pattern="^(admin|dispatcher|worker|customer)$")
    customer_id: int | None = None


class CustomerCreate(BaseModel):
    name: str = Field(min_length=1, max_length=100)


class CustomerUpdate(CustomerCreate):
    pass


class SiteCreate(BaseModel):
    customer_id: int
    name: str = Field(min_length=1, max_length=100)
    assignee_id: int = 1


class SiteUpdate(SiteCreate):
    pass


class PlantCreate(BaseModel):
    site_id: int
    species: str = Field(min_length=1, max_length=100)
    quantity: int = Field(gt=0)
    status: str = Field(default="alive", pattern="^(alive|dead|removed)$")
    entry_date: date | None = None
    position: str = Field(default="", max_length=100)


class PlantUpdate(PlantCreate):
    pass


class PlantStatusUpdate(BaseModel):
    status: str = Field(pattern="^(alive|dead|removed)$")


class TransferCreate(BaseModel):
    plant_id: int
    from_site_id: int | None = None
    to_site_id: int | None = None
    transfer_type: str = Field(pattern="^(enter|move|replace|exit)$")
    quantity: int = Field(gt=0)
    reason: str = Field(default="", max_length=500)
    occurred_at: datetime | None = None
    photo_sha256: str | None = Field(
        default=None, pattern="^[0-9a-f]{64}$"
    )


class SettlementCreate(BaseModel):
    customer_id: int
    period_start: date
    period_end: date
    amount: Decimal = Field(ge=0)


class DiseaseKbCreate(BaseModel):
    species: str = Field(min_length=1, max_length=100)
    name: str = Field(min_length=1, max_length=100)
    symptom: str = Field(min_length=1, max_length=4000)
    cause: str = Field(min_length=1, max_length=4000)
    treatment: str = Field(min_length=1, max_length=4000)
    status: str = Field(default="enabled", pattern="^(enabled|disabled)$")


class DiseaseKbUpdate(DiseaseKbCreate):
    pass


class DiseaseQuery(BaseModel):
    query: str = Field(min_length=1, max_length=1000)
    species: str | None = Field(default=None, max_length=100)
    top_k: int = Field(default=5, ge=1, le=20)
    candidate_k: int = Field(default=20, ge=5, le=50)


class PlanCreate(BaseModel):
    species: str = Field(min_length=1, max_length=100)
    operation: str = Field(min_length=1, max_length=30)
    cycle_days: int = Field(ge=1, le=365)
    standard: str = Field(default="", max_length=500)
    effective_from: date
    active: bool = True


class PlanUpdate(PlanCreate):
    pass


class PlanApply(BaseModel):
    plant_id: int
    assignee_id: int
    start_date: date


class TaskGenerate(BaseModel):
    target_date: date | None = None


class TaskDispatch(BaseModel):
    assignee_id: int


class WorkOrderCreate(BaseModel):
    task_id: int
    worker_id: int | None = None
    work_time: datetime
    operation: str = Field(min_length=1, max_length=30)
    dosage: str = Field(min_length=1, max_length=64)
    remark: str = Field(default="", max_length=500)
    disease_id: int | None = None


class AcceptanceCreate(BaseModel):
    checker_id: int | None = None
    result: str = Field(pattern="^(passed|rejected)$")
    comment: str = Field(default="", max_length=500)


class VerifyResponse(BaseModel):
    consistent: bool
    expected_hash: str
    actual_hash: str
    photo_hash: str | None = None
    photos_consistent: bool = True
    evidence_status: str = "confirmed"
    simulated: bool = True


class PhotoVerifyResponse(BaseModel):
    consistent: bool
    expected_photo_hash: str | None = None
    actual_photo_hash: str | None = None

