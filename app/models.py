from __future__ import annotations

from datetime import date, datetime, timezone
from decimal import Decimal

from sqlalchemy import (
    Date,
    DateTime,
    ForeignKey,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from .database import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class User(Base):
    __tablename__ = "sys_user"

    id: Mapped[int] = mapped_column(primary_key=True)
    username: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    password_hash: Mapped[str] = mapped_column(String(255))
    role: Mapped[str] = mapped_column(String(20), index=True)
    customer_id: Mapped[int | None] = mapped_column(
        ForeignKey("customer.id"), nullable=True, index=True
    )
    active: Mapped[bool] = mapped_column(default=True)


class Customer(Base):
    __tablename__ = "customer"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(100), unique=True)


class Site(Base):
    __tablename__ = "site"

    id: Mapped[int] = mapped_column(primary_key=True)
    customer_id: Mapped[int] = mapped_column(ForeignKey("customer.id"), index=True)
    name: Mapped[str] = mapped_column(String(100))
    assignee_id: Mapped[int] = mapped_column(Integer, default=1)


class Plant(Base):
    __tablename__ = "plant"

    id: Mapped[int] = mapped_column(primary_key=True)
    site_id: Mapped[int] = mapped_column(ForeignKey("site.id"), index=True)
    species: Mapped[str] = mapped_column(String(100))
    quantity: Mapped[int] = mapped_column(Integer)
    status: Mapped[str] = mapped_column(String(20), default="alive")


class PlantTransfer(Base):
    __tablename__ = "plant_transfer"

    id: Mapped[int] = mapped_column(primary_key=True)
    plant_id: Mapped[int] = mapped_column(ForeignKey("plant.id"), index=True)
    from_site_id: Mapped[int | None] = mapped_column(
        ForeignKey("site.id"), nullable=True, index=True
    )
    to_site_id: Mapped[int | None] = mapped_column(
        ForeignKey("site.id"), nullable=True, index=True
    )
    transfer_type: Mapped[str] = mapped_column(String(20))
    quantity: Mapped[int] = mapped_column(Integer)
    reason: Mapped[str] = mapped_column(String(500), default="")
    operator_id: Mapped[int] = mapped_column(Integer, index=True)
    occurred_at: Mapped[str] = mapped_column(String(40))
    photo_sha256: Mapped[str | None] = mapped_column(String(64), nullable=True)


class MaintenancePlan(Base):
    __tablename__ = "maintenance_plan"

    id: Mapped[int] = mapped_column(primary_key=True)
    species: Mapped[str] = mapped_column(String(100), index=True)
    operation: Mapped[str] = mapped_column(String(30))
    cycle_days: Mapped[int] = mapped_column(Integer)
    standard: Mapped[str] = mapped_column(String(500), default="")
    effective_from: Mapped[date] = mapped_column(Date)
    active: Mapped[bool] = mapped_column(default=True)


class PlanItem(Base):
    __tablename__ = "plan_item"
    __table_args__ = (
        UniqueConstraint("plan_id", "plant_id", name="uq_plan_item_plan_plant"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    plan_id: Mapped[int] = mapped_column(ForeignKey("maintenance_plan.id"), index=True)
    plant_id: Mapped[int] = mapped_column(ForeignKey("plant.id"), index=True)
    assignee_id: Mapped[int] = mapped_column(Integer, index=True)
    next_date: Mapped[date] = mapped_column(Date)
    active: Mapped[bool] = mapped_column(default=True)


class MaintenanceTask(Base):
    __tablename__ = "maintenance_task"
    __table_args__ = (
        UniqueConstraint(
            "plan_item_id",
            "plant_id",
            "plan_date",
            name="uq_task_plan_item_plant_date",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    plan_item_id: Mapped[int | None] = mapped_column(
        ForeignKey("plan_item.id"), nullable=True, index=True
    )
    plant_id: Mapped[int] = mapped_column(ForeignKey("plant.id"), index=True)
    plan_date: Mapped[date] = mapped_column(Date)
    assignee_id: Mapped[int] = mapped_column(Integer)
    operation: Mapped[str] = mapped_column(String(30), default="养护")
    status: Mapped[str] = mapped_column(String(20), default="pending")
    rework_of_task_id: Mapped[int | None] = mapped_column(
        ForeignKey("maintenance_task.id"), nullable=True, index=True
    )


class WorkOrder(Base):
    __tablename__ = "work_order"

    id: Mapped[int] = mapped_column(primary_key=True)
    task_id: Mapped[int] = mapped_column(ForeignKey("maintenance_task.id"), unique=True)
    worker_id: Mapped[int] = mapped_column(Integer)
    # SQLite drops timezone metadata. Keep the canonical ISO-8601 string so
    # evidence verification is stable across database backends.
    work_time: Mapped[str] = mapped_column(String(40))
    operation: Mapped[str] = mapped_column(String(30))
    dosage: Mapped[str] = mapped_column(String(64))
    remark: Mapped[str] = mapped_column(String(500), default="")
    status: Mapped[str] = mapped_column(String(20), default="submitted")


class Acceptance(Base):
    __tablename__ = "acceptance"

    id: Mapped[int] = mapped_column(primary_key=True)
    order_id: Mapped[int] = mapped_column(ForeignKey("work_order.id"), unique=True)
    checker_id: Mapped[int] = mapped_column(Integer)
    result: Mapped[str] = mapped_column(String(20))
    comment: Mapped[str] = mapped_column(String(500))
    check_time: Mapped[str] = mapped_column(String(40))


class Settlement(Base):
    __tablename__ = "settlement"
    __table_args__ = (
        UniqueConstraint(
            "customer_id",
            "period_start",
            "period_end",
            name="uq_settlement_customer_period",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    customer_id: Mapped[int] = mapped_column(
        ForeignKey("customer.id"), index=True
    )
    period_start: Mapped[date] = mapped_column(Date)
    period_end: Mapped[date] = mapped_column(Date)
    amount: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    task_count: Mapped[int] = mapped_column(Integer, default=0)
    status: Mapped[str] = mapped_column(String(20), default="draft")
    confirmed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow
    )


class Evidence(Base):
    __tablename__ = "evidence"
    __table_args__ = (UniqueConstraint("biz_type", "biz_id", name="uq_evidence_biz"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    biz_type: Mapped[str] = mapped_column(String(32))
    biz_id: Mapped[int] = mapped_column(Integer)
    payload_json: Mapped[str] = mapped_column(Text)
    data_hash: Mapped[str] = mapped_column(String(64))
    photo_hash: Mapped[str | None] = mapped_column(String(64), nullable=True)
    tx_hash: Mapped[str] = mapped_column(String(66), unique=True)
    block_number: Mapped[int] = mapped_column(Integer)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class WorkPhoto(Base):
    __tablename__ = "work_photo"
    __table_args__ = (
        UniqueConstraint("order_id", "sha256", name="uq_work_photo_order_sha"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    order_id: Mapped[int] = mapped_column(
        ForeignKey("work_order.id"), index=True
    )
    path: Mapped[str] = mapped_column(String(255))
    original_name: Mapped[str] = mapped_column(String(255))
    size: Mapped[int] = mapped_column(Integer)
    mime_type: Mapped[str] = mapped_column(String(64))
    sha256: Mapped[str] = mapped_column(String(64), index=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow
    )


class TaskAssignmentLog(Base):
    __tablename__ = "task_assignment_log"

    id: Mapped[int] = mapped_column(primary_key=True)
    task_id: Mapped[int] = mapped_column(
        ForeignKey("maintenance_task.id"), index=True
    )
    from_user_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    to_user_id: Mapped[int] = mapped_column(Integer)
    changed_by: Mapped[int] = mapped_column(Integer)
    changed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

