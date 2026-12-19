from __future__ import annotations

from collections.abc import Generator
from datetime import datetime, timezone
import json
import logging
import os
from pathlib import Path

from fastapi import Depends, FastAPI, File, HTTPException, UploadFile, status
from fastapi.responses import FileResponse
from sqlalchemy import delete, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, sessionmaker

from .auth import (
    Identity,
    TokenCodec,
    current_identity,
    hash_password,
    require_customer_access,
    require_roles,
    verify_password,
)
from .database import (
    Base,
    build_database,
    ensure_schema,
    session_dependency,
)
from .evidence import (
    EvidenceBackend,
    LocalLedger,
    acceptance_payload,
    create_evidence,
    reconcile_evidence,
    retry_pending_evidence,
    order_payload,
    settlement_payload,
    transfer_payload,
)
from .models import (
    Acceptance,
    Customer,
    DiseaseKb,
    Evidence,
    MaintenancePlan,
    MaintenanceTask,
    Plant,
    PlantTransfer,
    PlanItem,
    Settlement,
    Site,
    TaskAssignmentLog,
    User,
    WorkOrder,
    WorkPhoto,
)
from .photos import (
    MAX_PHOTOS,
    SavedPhoto,
    combine_photo_hashes,
    default_upload_dir,
    file_sha256,
    remove_photo,
    resolve_photo,
    save_photo,
)
from .rag import RagEngine
from .schemas import (
    AcceptanceCreate,
    CustomerCreate,
    CustomerUpdate,
    DiseaseKbCreate,
    DiseaseKbUpdate,
    DiseaseQuery,
    LoginRequest,
    PhotoVerifyResponse,
    PlanApply,
    PlanCreate,
    PlanUpdate,
    PlantCreate,
    PlantStatusUpdate,
    PlantUpdate,
    SiteCreate,
    SiteUpdate,
    SettlementCreate,
    TaskDispatch,
    TaskGenerate,
    TransferCreate,
    UserCreate,
    VerifyResponse,
    WorkOrderCreate,
)
from .scheduling import (
    create_rework_task,
    generate_due_tasks,
    mark_overdue_tasks,
)
from .runner import install_scheduler


logger = logging.getLogger(__name__)


def photo_json(photo: WorkPhoto) -> dict:
    return {
        "id": photo.id,
        "order_id": photo.order_id,
        "original_name": photo.original_name,
        "size": photo.size,
        "mime_type": photo.mime_type,
        "sha256": photo.sha256,
    }


def transfer_json(transfer: PlantTransfer) -> dict:
    return {
        "id": transfer.id,
        "plant_id": transfer.plant_id,
        "from_site_id": transfer.from_site_id,
        "to_site_id": transfer.to_site_id,
        "transfer_type": transfer.transfer_type,
        "quantity": transfer.quantity,
        "reason": transfer.reason,
        "operator_id": transfer.operator_id,
        "occurred_at": transfer.occurred_at,
        "photo_sha256": transfer.photo_sha256,
    }


def settlement_json(settlement: Settlement) -> dict:
    return {
        "id": settlement.id,
        "customer_id": settlement.customer_id,
        "period_start": settlement.period_start.isoformat(),
        "period_end": settlement.period_end.isoformat(),
        "amount": float(settlement.amount),
        "task_count": settlement.task_count,
        "status": settlement.status,
        "confirmed_at": (
            settlement.confirmed_at.isoformat()
            if settlement.confirmed_at is not None
            else None
        ),
    }


def disease_json(disease: DiseaseKb) -> dict:
    return {
        "id": disease.id,
        "species": disease.species,
        "name": disease.name,
        "symptom": disease.symptom,
        "cause": disease.cause,
        "treatment": disease.treatment,
        "status": disease.status,
        "version": disease.version,
    }


def require_evidence_scope(
    db: Session, identity: Identity, biz_type: str, biz_id: int
) -> None:
    if identity.role != "customer":
        return
    if biz_type == "WORK_ORDER":
        order = db.get(WorkOrder, biz_id)
        task = db.get(MaintenanceTask, order.task_id) if order else None
        plant = db.get(Plant, task.plant_id) if task else None
        site = db.get(Site, plant.site_id) if plant else None
    elif biz_type == "TRANSFER":
        transfer = db.get(PlantTransfer, biz_id)
        plant = db.get(Plant, transfer.plant_id) if transfer else None
        site = db.get(Site, plant.site_id) if plant else None
    elif biz_type == "SETTLEMENT":
        settlement = db.get(Settlement, biz_id)
        site = None
        if settlement is None:
            raise HTTPException(404, "settlement not found")
        require_customer_access(identity, settlement.customer_id)
        return
    else:
        raise HTTPException(403, "customer cannot inspect this evidence")
    if site is None:
        raise HTTPException(404, "evidence scope not found")
    require_customer_access(identity, site.customer_id)


def order_for_identity(
    db: Session, identity: Identity, order_id: int
) -> WorkOrder:
    order = db.get(WorkOrder, order_id)
    if order is None:
        raise HTTPException(404, "work order not found")
    if identity.role in {"admin", "dispatcher"}:
        return order
    if identity.role == "worker":
        if order.worker_id != identity.id:
            raise HTTPException(403, "work order is not assigned to you")
        return order
    if identity.role == "customer":
        task = db.get(MaintenanceTask, order.task_id)
        plant = db.get(Plant, task.plant_id) if task else None
        site = db.get(Site, plant.site_id) if plant else None
        if site is None:
            raise HTTPException(404, "work order not found")
        require_customer_access(identity, site.customer_id)
        return order
    raise HTTPException(403, "role is not allowed")


def photo_integrity(
    db: Session,
    order_id: int,
    root: Path,
    expected_hash: str | None,
) -> tuple[bool, str | None]:
    photos = db.scalars(
        select(WorkPhoto)
        .where(WorkPhoto.order_id == order_id)
        .order_by(WorkPhoto.id)
    ).all()
    if not photos:
        return (expected_hash is None, None)

    hashes: list[str | None] = []
    consistent = True
    for photo in photos:
        try:
            path = resolve_photo(root, photo.path)
        except HTTPException:
            consistent = False
            hashes.append(None)
            continue
        if not path.is_file():
            consistent = False
            hashes.append(None)
            continue
        current = file_sha256(path)
        if current != photo.sha256:
            consistent = False
        hashes.append(current)

    if any(item is None for item in hashes):
        actual = None
    else:
        actual = combine_photo_hashes(
            [item for item in hashes if item is not None]
        )
    if expected_hash is not None and actual != expected_hash:
        consistent = False
    return (consistent, actual)


def create_app(
    database_url: str | None = None,
    backend: EvidenceBackend | None = None,
    jwt_secret: str | None = None,
    enable_test_routes: bool = False,
    upload_dir: str | Path | None = None,
    rag_engine: RagEngine | None = None,
) -> FastAPI:
    database_url = (
        database_url
        or os.environ.get("PLANT_CARE_DB_URL")
        or "sqlite:///./plant_care.db"
    )
    engine, factory = build_database(database_url)
    ledger = backend or LocalLedger()
    app = FastAPI(title="Plant Care Minimal Service", version="0.1.0")
    app.state.engine = engine
    app.state.session_factory = factory
    app.state.ledger = ledger
    app.state.upload_dir = (
        Path(upload_dir).resolve() if upload_dir is not None else default_upload_dir()
    )
    app.state.rag_engine = rag_engine
    secret = jwt_secret or os.environ.get("PLANT_CARE_JWT_SECRET")
    if not secret:
        if os.environ.get("PLANT_CARE_ENV", "").lower() == "production":
            raise RuntimeError("PLANT_CARE_JWT_SECRET is required in production")
        secret = "dev-only-change-this-secret-before-deployment"
        logger.warning("using development JWT secret; set PLANT_CARE_JWT_SECRET")
    app.state.token_codec = TokenCodec(secret)
    install_scheduler(app)

    def get_session() -> Generator[Session, None, None]:
        yield from session_dependency(factory)

    def get_rag_engine() -> RagEngine:
        if app.state.rag_engine is None:
            app.state.rag_engine = RagEngine()
        return app.state.rag_engine

    Base.metadata.create_all(engine)
    ensure_schema(engine)

    @app.get("/api/health")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    @app.post("/api/auth/login")
    def login(body: LoginRequest, db: Session = Depends(get_session)):
        user = db.scalar(select(User).where(User.username == body.username))
        if user is None or not user.active or not verify_password(
            body.password, user.password_hash
        ):
            raise HTTPException(401, "invalid username or password")
        token = app.state.token_codec.issue(user.id)
        return {
            "access_token": token,
            "token_type": "bearer",
            "user": {
                "id": user.id,
                "username": user.username,
                "role": user.role,
                "customer_id": user.customer_id,
            },
        }

    @app.get("/api/auth/me")
    def me(identity: Identity = Depends(current_identity)):
        return identity.__dict__

    @app.post("/api/users", status_code=status.HTTP_201_CREATED)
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
        return {
            "id": user.id,
            "username": user.username,
            "role": user.role,
            "customer_id": user.customer_id,
        }

    @app.get(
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
            {
                "id": user.id,
                "username": user.username,
                "role": user.role,
                "customer_id": user.customer_id,
                "active": user.active,
            }
            for user in db.scalars(query).all()
        ]

    @app.post(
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

    @app.put(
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

    @app.delete(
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

    @app.post(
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

    @app.put(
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
        return {
            "id": site.id,
            "customer_id": site.customer_id,
            "name": site.name,
            "assignee_id": site.assignee_id,
        }

    @app.delete(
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

    @app.post(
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
        return {
            "id": plant.id,
            "site_id": plant.site_id,
            "species": plant.species,
            "quantity": plant.quantity,
            "status": plant.status,
            "entry_date": (
                plant.entry_date.isoformat() if plant.entry_date else None
            ),
            "position": plant.position,
        }

    @app.put(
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
        return {
            "id": plant.id,
            "site_id": plant.site_id,
            "species": plant.species,
            "quantity": plant.quantity,
            "status": plant.status,
            "entry_date": (
                plant.entry_date.isoformat() if plant.entry_date else None
            ),
            "position": plant.position,
        }

    @app.delete(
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

    @app.get(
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

    @app.get(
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
        return [
            {
                "id": site.id,
                "customer_id": site.customer_id,
                "name": site.name,
                "assignee_id": site.assignee_id,
            }
            for site in db.scalars(query).all()
        ]

    @app.get(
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
        return [
            {
                "id": plant.id,
                "site_id": plant.site_id,
                "species": plant.species,
                "quantity": plant.quantity,
                "status": plant.status,
                "entry_date": (
                    plant.entry_date.isoformat() if plant.entry_date else None
                ),
                "position": plant.position,
            }
            for plant in db.scalars(query).all()
        ]

    @app.put(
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

    @app.post(
        "/api/transfers",
        status_code=status.HTTP_201_CREATED,
        dependencies=[Depends(require_roles("admin", "dispatcher"))],
    )
    def create_transfer(
        body: TransferCreate,
        identity: Identity = Depends(current_identity),
        db: Session = Depends(get_session),
    ):
        plant = db.get(Plant, body.plant_id)
        if plant is None:
            raise HTTPException(404, "plant not found")
        if body.quantity > plant.quantity:
            raise HTTPException(400, "quantity exceeds plant quantity")
        current_site = db.get(Site, plant.site_id)
        if current_site is None:
            raise HTTPException(404, "site not found")

        to_site = (
            db.get(Site, body.to_site_id) if body.to_site_id is not None else None
        )
        from_site_id = (
            body.from_site_id
            if body.from_site_id is not None
            else plant.site_id
        )
        from_site = db.get(Site, from_site_id)

        if body.transfer_type == "enter":
            if to_site is None:
                to_site = current_site
            from_site_id = None
            plant.site_id = to_site.id
            plant.status = "alive"
        elif body.transfer_type in {"move", "replace"}:
            if to_site is None:
                raise HTTPException(400, "to_site_id is required")
            if from_site is None:
                raise HTTPException(404, "from site not found")
            if from_site_id != plant.site_id:
                raise HTTPException(409, "from_site_id does not match current site")
            if from_site.customer_id != to_site.customer_id:
                raise HTTPException(409, "cross-customer transfer is not allowed")
            plant.site_id = to_site.id
            plant.status = "alive"
        else:
            if body.to_site_id is not None:
                raise HTTPException(400, "exit cannot have to_site_id")
            if from_site is None:
                raise HTTPException(404, "from site not found")
            if from_site_id != plant.site_id:
                raise HTTPException(409, "from_site_id does not match current site")
            to_site = None
            plant.status = "removed"

        transfer = PlantTransfer(
            plant_id=plant.id,
            from_site_id=from_site_id,
            to_site_id=to_site.id if to_site is not None else None,
            transfer_type=body.transfer_type,
            quantity=body.quantity,
            reason=body.reason,
            operator_id=identity.id,
            occurred_at=(
                body.occurred_at.isoformat()
                if body.occurred_at is not None
                else datetime.now(timezone.utc).isoformat()
            ),
            photo_sha256=body.photo_sha256,
        )
        db.add(transfer)
        db.flush()
        evidence = create_evidence(
            db, ledger, "TRANSFER", transfer.id, transfer_payload(transfer)
        )
        db.commit()
        return {
            **transfer_json(transfer),
            "evidence_id": evidence.id,
            "tx_hash": evidence.tx_hash,
        }

    @app.get(
        "/api/transfers",
        dependencies=[
            Depends(require_roles("admin", "dispatcher", "customer"))
        ],
    )
    def list_transfers(
        plant_id: int | None = None,
        identity: Identity = Depends(current_identity),
        db: Session = Depends(get_session),
    ):
        query = select(PlantTransfer).order_by(PlantTransfer.id.desc())
        if plant_id is not None:
            query = query.where(PlantTransfer.plant_id == plant_id)
        if identity.role == "customer":
            query = (
                query.join(Plant, Plant.id == PlantTransfer.plant_id)
                .join(Site, Site.id == Plant.site_id)
                .where(Site.customer_id == identity.customer_id)
            )
        return [transfer_json(transfer) for transfer in db.scalars(query).all()]

    @app.post(
        "/api/settlements",
        status_code=status.HTTP_201_CREATED,
        dependencies=[Depends(require_roles("admin", "dispatcher"))],
    )
    def create_settlement(
        body: SettlementCreate,
        db: Session = Depends(get_session),
    ):
        if body.period_start > body.period_end:
            raise HTTPException(400, "period_start must not be after period_end")
        if db.get(Customer, body.customer_id) is None:
            raise HTTPException(404, "customer not found")
        task_count = (
            db.scalar(
                select(func.count())
                .select_from(MaintenanceTask)
                .join(Plant, Plant.id == MaintenanceTask.plant_id)
                .join(Site, Site.id == Plant.site_id)
                .where(
                    Site.customer_id == body.customer_id,
                    MaintenanceTask.plan_date >= body.period_start,
                    MaintenanceTask.plan_date <= body.period_end,
                )
            )
            or 0
        )
        settlement = Settlement(
            customer_id=body.customer_id,
            period_start=body.period_start,
            period_end=body.period_end,
            amount=body.amount,
            task_count=task_count,
            status="draft",
        )
        db.add(settlement)
        try:
            db.flush()
        except IntegrityError:
            db.rollback()
            raise HTTPException(409, "settlement period already exists") from None
        evidence = create_evidence(
            db, ledger, "SETTLEMENT", settlement.id, settlement_payload(settlement)
        )
        db.commit()
        return {
            **settlement_json(settlement),
            "evidence_id": evidence.id,
            "tx_hash": evidence.tx_hash,
        }

    @app.get(
        "/api/settlements",
        dependencies=[
            Depends(require_roles("admin", "dispatcher", "customer"))
        ],
    )
    def list_settlements(
        identity: Identity = Depends(current_identity),
        db: Session = Depends(get_session),
    ):
        query = select(Settlement).order_by(Settlement.id.desc())
        if identity.role == "customer":
            query = query.where(Settlement.customer_id == identity.customer_id)
        return [
            settlement_json(settlement)
            for settlement in db.scalars(query).all()
        ]

    @app.put(
        "/api/settlements/{settlement_id}/confirm",
        dependencies=[Depends(require_roles("admin", "dispatcher"))],
    )
    def confirm_settlement(
        settlement_id: int,
        db: Session = Depends(get_session),
    ):
        settlement = db.get(Settlement, settlement_id)
        if settlement is None:
            raise HTTPException(404, "settlement not found")
        if settlement.status != "draft":
            raise HTTPException(409, "only draft settlements can be confirmed")
        settlement.status = "confirmed"
        settlement.confirmed_at = datetime.now(timezone.utc)
        db.commit()
        return settlement_json(settlement)

    @app.post(
        "/api/plans",
        status_code=status.HTTP_201_CREATED,
        dependencies=[Depends(require_roles("admin", "dispatcher"))],
    )
    def create_plan(
        body: PlanCreate,
        db: Session = Depends(get_session),
    ):
        plan = MaintenancePlan(**body.model_dump())
        db.add(plan)
        db.commit()
        db.refresh(plan)
        return {"id": plan.id, "species": plan.species, "operation": plan.operation}

    @app.put(
        "/api/plans/{plan_id}",
        dependencies=[Depends(require_roles("admin", "dispatcher"))],
    )
    def update_plan(
        plan_id: int,
        body: PlanUpdate,
        db: Session = Depends(get_session),
    ):
        plan = db.get(MaintenancePlan, plan_id)
        if plan is None:
            raise HTTPException(404, "plan not found")
        for key, value in body.model_dump().items():
            setattr(plan, key, value)
        db.commit()
        db.refresh(plan)
        return {
            "id": plan.id,
            "species": plan.species,
            "operation": plan.operation,
            "cycle_days": plan.cycle_days,
            "effective_from": plan.effective_from.isoformat(),
            "active": plan.active,
        }

    @app.delete(
        "/api/plans/{plan_id}",
        status_code=status.HTTP_204_NO_CONTENT,
        dependencies=[Depends(require_roles("admin", "dispatcher"))],
    )
    def delete_plan(
        plan_id: int,
        db: Session = Depends(get_session),
    ):
        plan = db.get(MaintenancePlan, plan_id)
        if plan is None:
            raise HTTPException(404, "plan not found")
        item_ids = db.scalars(
            select(PlanItem.id).where(PlanItem.plan_id == plan_id)
        ).all()
        if item_ids and db.scalar(
            select(func.count())
            .select_from(MaintenanceTask)
            .where(MaintenanceTask.plan_item_id.in_(item_ids))
        ):
            raise HTTPException(
                409, "plan already generated tasks, disable it instead"
            )
        if item_ids:
            db.execute(
                delete(PlanItem).where(PlanItem.plan_id == plan_id)
            )
        db.delete(plan)
        db.commit()
        return None

    @app.get(
        "/api/plans",
        dependencies=[Depends(require_roles("admin", "dispatcher"))],
    )
    def list_plans(db: Session = Depends(get_session)):
        plans = db.scalars(select(MaintenancePlan).order_by(MaintenancePlan.id)).all()
        return [
            {
                "id": plan.id,
                "species": plan.species,
                "operation": plan.operation,
                "cycle_days": plan.cycle_days,
                "effective_from": plan.effective_from.isoformat(),
                "active": plan.active,
            }
            for plan in plans
        ]

    @app.post(
        "/api/plans/{plan_id}/apply",
        status_code=status.HTTP_201_CREATED,
        dependencies=[Depends(require_roles("admin", "dispatcher"))],
    )
    def apply_plan(
        plan_id: int,
        body: PlanApply,
        db: Session = Depends(get_session),
    ):
        plan = db.get(MaintenancePlan, plan_id)
        if plan is None:
            raise HTTPException(404, "plan not found")
        plant = db.get(Plant, body.plant_id)
        if plant is None:
            raise HTTPException(404, "plant not found")
        if plant.species != plan.species:
            raise HTTPException(409, "plant species does not match plan")
        assignee = db.get(User, body.assignee_id)
        if assignee is None or assignee.role != "worker" or not assignee.active:
            raise HTTPException(400, "assignee must be an active worker")
        if body.start_date < plan.effective_from:
            raise HTTPException(400, "start_date is before plan effective date")
        item = PlanItem(
            plan_id=plan.id,
            plant_id=plant.id,
            assignee_id=assignee.id,
            next_date=body.start_date,
        )
        db.add(item)
        try:
            db.commit()
        except IntegrityError:
            db.rollback()
            raise HTTPException(409, "plan already applied to this plant") from None
        db.refresh(item)
        return {"id": item.id, "next_date": item.next_date.isoformat()}

    @app.post(
        "/api/tasks/generate",
        dependencies=[Depends(require_roles("admin", "dispatcher"))],
    )
    def generate_tasks(
        body: TaskGenerate,
        db: Session = Depends(get_session),
    ):
        target = body.target_date or datetime.now().date()
        created, advanced = generate_due_tasks(db, target)
        return {
            "target_date": target.isoformat(),
            "created": created,
            "advanced": advanced,
        }

    @app.post(
        "/api/tasks/overdue",
        dependencies=[Depends(require_roles("admin", "dispatcher"))],
    )
    def mark_overdue(
        db: Session = Depends(get_session),
    ):
        today = datetime.now().date()
        marked = mark_overdue_tasks(db, today)
        return {"target_date": today.isoformat(), "marked": marked}

    @app.get(
        "/api/tasks",
        dependencies=[
            Depends(require_roles("admin", "dispatcher", "worker", "customer"))
        ],
    )
    def list_tasks(
        identity: Identity = Depends(current_identity),
        db: Session = Depends(get_session),
    ):
        query = select(MaintenanceTask).order_by(
            MaintenanceTask.plan_date, MaintenanceTask.id
        )
        if identity.role == "worker":
            query = query.where(MaintenanceTask.assignee_id == identity.id)
        elif identity.role == "customer":
            query = (
                query.join(Plant, Plant.id == MaintenanceTask.plant_id)
                .join(Site, Site.id == Plant.site_id)
                .where(Site.customer_id == identity.customer_id)
            )
        tasks = db.scalars(query).all()
        plant_ids = {task.plant_id for task in tasks}
        species_by_plant = {
            plant.id: plant.species
            for plant in db.scalars(
                select(Plant).where(Plant.id.in_(plant_ids))
            ).all()
        }
        return [
            {
                "id": task.id,
                "plant_id": task.plant_id,
                "species": species_by_plant.get(task.plant_id, ""),
                "plan_date": task.plan_date.isoformat(),
                "assignee_id": task.assignee_id,
                "operation": task.operation,
                "status": task.status,
                "rework_of_task_id": task.rework_of_task_id,
            }
            for task in tasks
        ]

    @app.get(
        "/api/work-orders",
        dependencies=[
            Depends(require_roles("admin", "dispatcher", "worker", "customer"))
        ],
    )
    def list_work_orders(
        identity: Identity = Depends(current_identity),
        db: Session = Depends(get_session),
    ):
        query = select(WorkOrder).order_by(WorkOrder.id.desc())
        if identity.role == "worker":
            query = query.where(WorkOrder.worker_id == identity.id)
        elif identity.role == "customer":
            query = (
                query.join(
                    MaintenanceTask,
                    MaintenanceTask.id == WorkOrder.task_id,
                )
                .join(Plant, Plant.id == MaintenanceTask.plant_id)
                .join(Site, Site.id == Plant.site_id)
                .where(Site.customer_id == identity.customer_id)
            )
        return [
            {
                "id": order.id,
                "task_id": order.task_id,
                "worker_id": order.worker_id,
                "work_time": order.work_time,
                "operation": order.operation,
                "dosage": order.dosage,
                "remark": order.remark,
                "status": order.status,
                "disease_id": order.disease_id,
            }
            for order in db.scalars(query).all()
        ]

    @app.get(
        "/api/statistics/summary",
        dependencies=[
            Depends(require_roles("admin", "dispatcher", "customer"))
        ],
    )
    def statistics_summary(
        identity: Identity = Depends(current_identity),
        db: Session = Depends(get_session),
    ):
        customer_id = identity.customer_id if identity.role == "customer" else None
        if identity.role == "customer":
            customer_count = 1 if customer_id is not None else 0
            site_count = (
                db.scalar(
                    select(func.count())
                    .select_from(Site)
                    .where(Site.customer_id == customer_id)
                )
                or 0
            )
            plant_total = (
                db.scalar(
                    select(func.coalesce(func.sum(Plant.quantity), 0))
                    .join(Site, Site.id == Plant.site_id)
                    .where(Site.customer_id == customer_id)
                )
                or 0
            )
            plant_alive = (
                db.scalar(
                    select(func.coalesce(func.sum(Plant.quantity), 0))
                    .join(Site, Site.id == Plant.site_id)
                    .where(
                        Site.customer_id == customer_id,
                        Plant.status == "alive",
                    )
                )
                or 0
            )
            task_total = (
                db.scalar(
                    select(func.count())
                    .select_from(MaintenanceTask)
                    .join(Plant, Plant.id == MaintenanceTask.plant_id)
                    .join(Site, Site.id == Plant.site_id)
                    .where(Site.customer_id == customer_id)
                )
                or 0
            )
            task_completed = (
                db.scalar(
                    select(func.count())
                    .select_from(MaintenanceTask)
                    .join(Plant, Plant.id == MaintenanceTask.plant_id)
                    .join(Site, Site.id == Plant.site_id)
                    .where(
                        Site.customer_id == customer_id,
                        MaintenanceTask.status == "completed",
                    )
                )
                or 0
            )
        else:
            customer_count = (
                db.scalar(select(func.count()).select_from(Customer)) or 0
            )
            site_count = db.scalar(select(func.count()).select_from(Site)) or 0
            plant_total = (
                db.scalar(
                    select(func.coalesce(func.sum(Plant.quantity), 0))
                )
                or 0
            )
            plant_alive = (
                db.scalar(
                    select(func.coalesce(func.sum(Plant.quantity), 0)).where(
                        Plant.status == "alive"
                    )
                )
                or 0
            )
            task_total = (
                db.scalar(select(func.count()).select_from(MaintenanceTask)) or 0
            )
            task_completed = (
                db.scalar(
                    select(func.count())
                    .select_from(MaintenanceTask)
                    .where(MaintenanceTask.status == "completed")
                )
                or 0
            )

        def percent(part: int, total: int) -> float:
            return round(part / total * 100, 2) if total else 0.0

        return {
            "customer_count": int(customer_count),
            "site_count": int(site_count),
            "task_completion_rate": percent(int(task_completed), int(task_total)),
            "plant_survival_rate": percent(int(plant_alive), int(plant_total)),
            "task_total": int(task_total),
            "task_completed": int(task_completed),
            "plant_total": int(plant_total),
            "plant_alive": int(plant_alive),
        }

    @app.post(
        "/api/disease-kb",
        status_code=status.HTTP_201_CREATED,
        dependencies=[Depends(require_roles("admin", "dispatcher"))],
    )
    def create_disease(
        body: DiseaseKbCreate,
        db: Session = Depends(get_session),
    ):
        disease = DiseaseKb(**body.model_dump())
        db.add(disease)
        db.commit()
        db.refresh(disease)
        return {**disease_json(disease), "needs_rebuild": True}

    @app.put(
        "/api/disease-kb/{disease_id}",
        dependencies=[Depends(require_roles("admin", "dispatcher"))],
    )
    def update_disease(
        disease_id: int,
        body: DiseaseKbUpdate,
        db: Session = Depends(get_session),
    ):
        disease = db.get(DiseaseKb, disease_id)
        if disease is None:
            raise HTTPException(404, "disease entry not found")
        for key, value in body.model_dump().items():
            setattr(disease, key, value)
        disease.version += 1
        db.commit()
        db.refresh(disease)
        return {**disease_json(disease), "needs_rebuild": True}

    @app.get(
        "/api/disease-kb",
        dependencies=[
            Depends(require_roles("admin", "dispatcher", "worker", "customer"))
        ],
    )
    def list_disease(
        species: str | None = None,
        status_value: str | None = None,
        db: Session = Depends(get_session),
    ):
        query = select(DiseaseKb).order_by(DiseaseKb.id)
        if species:
            query = query.where(DiseaseKb.species == species)
        if status_value:
            query = query.where(DiseaseKb.status == status_value)
        return [disease_json(disease) for disease in db.scalars(query).all()]

    @app.post(
        "/api/disease-kb/rebuild",
        dependencies=[Depends(require_roles("admin", "dispatcher"))],
    )
    def rebuild_disease_index(
        db: Session = Depends(get_session),
    ):
        return get_rag_engine().rebuild(db)

    @app.post(
        "/api/disease/answer",
        dependencies=[
            Depends(require_roles("admin", "dispatcher", "worker", "customer"))
        ],
    )
    def disease_answer(
        body: DiseaseQuery,
        identity: Identity = Depends(current_identity),
        db: Session = Depends(get_session),
    ):
        return get_rag_engine().query(
            db,
            identity.id,
            body.query,
            body.species,
            body.top_k,
            body.candidate_k,
        )

    @app.put(
        "/api/tasks/{task_id}/dispatch",
        dependencies=[Depends(require_roles("admin", "dispatcher"))],
    )
    def dispatch_task(
        task_id: int,
        body: TaskDispatch,
        identity: Identity = Depends(require_roles("admin", "dispatcher")),
        db: Session = Depends(get_session),
    ):
        task = db.get(MaintenanceTask, task_id)
        if task is None:
            raise HTTPException(404, "task not found")
        if task.status not in {"pending", "overdue"}:
            raise HTTPException(409, "only pending or overdue tasks can be reassigned")
        assignee = db.get(User, body.assignee_id)
        if assignee is None or assignee.role != "worker" or not assignee.active:
            raise HTTPException(400, "assignee must be an active worker")
        previous = task.assignee_id
        task.assignee_id = assignee.id
        db.add(
            TaskAssignmentLog(
                task_id=task.id,
                from_user_id=previous,
                to_user_id=assignee.id,
                changed_by=identity.id,
            )
        )
        db.commit()
        return {
            "id": task.id,
            "assignee_id": task.assignee_id,
            "previous_assignee_id": previous,
        }

    @app.post(
        "/api/work-orders",
        status_code=status.HTTP_201_CREATED,
        dependencies=[Depends(require_roles("worker"))],
    )
    def submit_order(
        body: WorkOrderCreate,
        identity: Identity = Depends(current_identity),
        db: Session = Depends(get_session),
    ):
        task = db.get(MaintenanceTask, body.task_id)
        if task is None:
            raise HTTPException(404, "task not found")
        if task.assignee_id != identity.id:
            raise HTTPException(403, "task is not assigned to you")
        if task.status not in {"pending", "overdue"}:
            raise HTTPException(409, "task is not pending or overdue")
        if body.disease_id is not None:
            disease = db.get(DiseaseKb, body.disease_id)
            if disease is None or disease.status != "enabled":
                raise HTTPException(404, "disease entry not found or disabled")
            plant = db.get(Plant, task.plant_id)
            if plant is None or disease.species != plant.species:
                raise HTTPException(400, "disease species does not match plant")
        order = WorkOrder(
            **body.model_dump(exclude={"work_time", "worker_id"}),
            worker_id=identity.id,
            work_time=body.work_time.isoformat(),
        )
        task.status = "submitted"
        db.add(order)
        db.flush()
        evidence = create_evidence(db, ledger, "WORK_ORDER", order.id, order_payload(order))
        try:
            db.commit()
        except IntegrityError:
            db.rollback()
            raise HTTPException(409, "task already submitted") from None
        return {
            "id": order.id,
            "status": order.status,
            "disease_id": order.disease_id,
            "evidence_id": evidence.id,
            "tx_hash": evidence.tx_hash,
        }

    @app.post(
        "/api/work-orders/{order_id}/photos",
        status_code=status.HTTP_201_CREATED,
        dependencies=[Depends(require_roles("worker"))],
    )
    async def upload_work_photos(
        order_id: int,
        photos: list[UploadFile] = File(...),
        identity: Identity = Depends(current_identity),
        db: Session = Depends(get_session),
    ):
        order = order_for_identity(db, identity, order_id)
        if order.status != "submitted":
            raise HTTPException(409, "photos can only be uploaded before acceptance")
        if not 1 <= len(photos) <= MAX_PHOTOS:
            raise HTTPException(400, f"upload between 1 and {MAX_PHOTOS} photos")

        existing_count = (
            db.scalar(
                select(func.count())
                .select_from(WorkPhoto)
                .where(WorkPhoto.order_id == order.id)
            )
            or 0
        )
        if existing_count + len(photos) > MAX_PHOTOS:
            raise HTTPException(400, f"a work order can have at most {MAX_PHOTOS} photos")

        saved: list[SavedPhoto] = []

        def cleanup_files() -> None:
            for item in saved:
                remove_photo(app.state.upload_dir, item.relative_path)

        try:
            for upload in photos:
                saved.append(
                    await save_photo(upload, order.id, app.state.upload_dir)
                )

            rows: list[WorkPhoto] = []
            for item in saved:
                photo = WorkPhoto(
                    order_id=order.id,
                    path=item.relative_path,
                    original_name=item.original_name,
                    size=item.size,
                    mime_type=item.mime_type,
                    sha256=item.sha256,
                )
                db.add(photo)
                rows.append(photo)
            db.flush()

            all_photos = db.scalars(
                select(WorkPhoto)
                .where(WorkPhoto.order_id == order.id)
                .order_by(WorkPhoto.id)
            ).all()
            photo_hash = combine_photo_hashes(
                [row.sha256 for row in all_photos]
            )
            evidence = db.scalar(
                select(Evidence).where(
                    Evidence.biz_type == "WORK_ORDER",
                    Evidence.biz_id == order.id,
                )
            )
            if evidence is None:
                evidence = create_evidence(
                    db, ledger, "WORK_ORDER", order.id, order_payload(order)
                )
            evidence.photo_hash = photo_hash
            db.commit()
            return {
                "order_id": order.id,
                "photo_hash": photo_hash,
                "photos": [photo_json(photo) for photo in rows],
            }
        except IntegrityError:
            db.rollback()
            cleanup_files()
            raise HTTPException(409, "duplicate photo") from None
        except HTTPException:
            db.rollback()
            cleanup_files()
            raise
        except Exception:
            db.rollback()
            cleanup_files()
            raise

    @app.get(
        "/api/work-orders/{order_id}/photos",
        dependencies=[
            Depends(require_roles("admin", "dispatcher", "worker", "customer"))
        ],
    )
    def list_work_photos(
        order_id: int,
        identity: Identity = Depends(current_identity),
        db: Session = Depends(get_session),
    ):
        order = order_for_identity(db, identity, order_id)
        photos = db.scalars(
            select(WorkPhoto)
            .where(WorkPhoto.order_id == order.id)
            .order_by(WorkPhoto.id)
        ).all()
        return {
            "order_id": order.id,
            "photos": [photo_json(photo) for photo in photos],
        }

    @app.get(
        "/api/work-orders/{order_id}/photos/verify",
        dependencies=[
            Depends(require_roles("admin", "dispatcher", "worker", "customer"))
        ],
    )
    def verify_work_photos(
        order_id: int,
        identity: Identity = Depends(current_identity),
        db: Session = Depends(get_session),
    ) -> PhotoVerifyResponse:
        order = order_for_identity(db, identity, order_id)
        evidence = db.scalar(
            select(Evidence).where(
                Evidence.biz_type == "WORK_ORDER",
                Evidence.biz_id == order.id,
            )
        )
        expected = evidence.photo_hash if evidence else None
        consistent, actual = photo_integrity(
            db, order.id, app.state.upload_dir, expected
        )
        return PhotoVerifyResponse(
            consistent=consistent,
            expected_photo_hash=expected,
            actual_photo_hash=actual,
        )

    @app.get(
        "/api/work-orders/{order_id}/photos/{photo_id}",
        dependencies=[
            Depends(require_roles("admin", "dispatcher", "worker", "customer"))
        ],
    )
    def download_work_photo(
        order_id: int,
        photo_id: int,
        identity: Identity = Depends(current_identity),
        db: Session = Depends(get_session),
    ):
        order = order_for_identity(db, identity, order_id)
        photo = db.get(WorkPhoto, photo_id)
        if photo is None or photo.order_id != order.id:
            raise HTTPException(404, "photo not found")
        path = resolve_photo(app.state.upload_dir, photo.path)
        if not path.is_file():
            raise HTTPException(404, "photo file not found")
        return FileResponse(
            path,
            media_type=photo.mime_type,
            filename=photo.original_name,
        )

    @app.post(
        "/api/work-orders/{order_id}/accept",
        dependencies=[Depends(require_roles("admin", "dispatcher"))],
    )
    def accept_order(
        order_id: int,
        body: AcceptanceCreate,
        identity: Identity = Depends(require_roles("admin", "dispatcher")),
        db: Session = Depends(get_session),
    ):
        order = db.get(WorkOrder, order_id)
        if order is None:
            raise HTTPException(404, "work order not found")
        if order.status != "submitted":
            raise HTTPException(409, "work order already reviewed")
        acceptance = Acceptance(
            order_id=order.id,
            **body.model_dump(exclude={"checker_id"}),
            checker_id=identity.id,
            check_time=datetime.now(timezone.utc).isoformat(),
        )
        order.status = body.result
        task = db.get(MaintenanceTask, order.task_id)
        if task is None:
            raise HTTPException(404, "task not found")
        rework = None
        if body.result == "passed":
            task.status = "completed"
        else:
            task.status = "rejected"
        db.add(acceptance)
        db.flush()
        if body.result == "rejected":
            try:
                rework = create_rework_task(
                    db, task, datetime.now().date()
                )
            except ValueError:
                db.rollback()
                raise HTTPException(409, "no free rework date within 30 days") from None
        evidence = create_evidence(
            db,
            ledger,
            "ACCEPTANCE",
            acceptance.id,
            acceptance_payload(acceptance),
        )
        db.commit()
        return {
            "id": acceptance.id,
            "result": acceptance.result,
            "evidence_id": evidence.id,
            "tx_hash": evidence.tx_hash,
            "rework_task_id": rework.id if rework is not None else None,
            "rework_plan_date": (
                rework.plan_date.isoformat() if rework is not None else None
            ),
        }

    @app.get(
        "/api/evidence/{biz_type}/{biz_id}",
        dependencies=[
            Depends(require_roles("admin", "dispatcher", "worker", "customer"))
        ],
    )
    def get_evidence(
        biz_type: str,
        biz_id: int,
        identity: Identity = Depends(current_identity),
        db: Session = Depends(get_session),
    ):
        evidence = db.scalar(
            select(Evidence).where(
                Evidence.biz_type == biz_type,
                Evidence.biz_id == biz_id,
            )
        )
        if evidence is None:
            raise HTTPException(404, "evidence not found")
        require_evidence_scope(db, identity, biz_type, biz_id)
        receipt = json.loads(evidence.receipt_json) if evidence.receipt_json else None
        return {
            "biz_type": evidence.biz_type,
            "biz_id": evidence.biz_id,
            "data_hash": evidence.data_hash,
            "photo_hash": evidence.photo_hash,
            "tx_hash": evidence.tx_hash,
            "block_number": evidence.block_number,
            "status": evidence.status,
            "simulated": evidence.simulated,
            "retry_count": evidence.retry_count,
            "next_retry_at": (
                evidence.next_retry_at.isoformat()
                if evidence.next_retry_at is not None
                else None
            ),
            "last_error": evidence.last_error,
            "receipt": receipt,
        }

    @app.post(
        "/api/evidence/retry",
        dependencies=[Depends(require_roles("admin", "dispatcher"))],
    )
    def retry_evidence(
        force: bool = False,
        db: Session = Depends(get_session),
    ):
        result = retry_pending_evidence(db, ledger, force=force)
        db.commit()
        return result

    @app.post(
        "/api/evidence/reconcile",
        dependencies=[Depends(require_roles("admin", "dispatcher"))],
    )
    def reconcile(
        db: Session = Depends(get_session),
    ):
        return reconcile_evidence(db, ledger)

    @app.post(
        "/api/evidence/{biz_type}/{biz_id}/verify",
        dependencies=[
            Depends(require_roles("admin", "dispatcher", "worker", "customer"))
        ],
    )
    def verify_evidence(
        biz_type: str,
        biz_id: int,
        identity: Identity = Depends(
            require_roles("admin", "dispatcher", "worker", "customer")
        ),
        db: Session = Depends(get_session),
    ) -> VerifyResponse:
        evidence = db.scalar(
            select(Evidence).where(
                Evidence.biz_type == biz_type,
                Evidence.biz_id == biz_id,
            )
        )
        if evidence is None:
            raise HTTPException(404, "evidence not found")
        require_evidence_scope(db, identity, biz_type, biz_id)
        if biz_type == "WORK_ORDER":
            record = db.get(WorkOrder, biz_id)
            if record is None:
                raise HTTPException(404, "work order not found")
            payload = order_payload(record)
        elif biz_type == "ACCEPTANCE":
            record = db.get(Acceptance, biz_id)
            if record is None:
                raise HTTPException(404, "acceptance not found")
            payload = acceptance_payload(record)
        elif biz_type == "TRANSFER":
            record = db.get(PlantTransfer, biz_id)
            if record is None:
                raise HTTPException(404, "transfer not found")
            payload = transfer_payload(record)
        elif biz_type == "SETTLEMENT":
            record = db.get(Settlement, biz_id)
            if record is None:
                raise HTTPException(404, "settlement not found")
            payload = settlement_payload(record)
        else:
            raise HTTPException(400, "unsupported evidence type")
        from .evidence import canonical_hash
        import json

        frozen_payload = json.loads(evidence.payload_json)
        # A status transition is a new lifecycle event. Verify the immutable
        # fields captured when the evidence was created; the mutable status
        # is evidenced separately by the acceptance record.
        current_payload = dict(payload)
        if "status" in frozen_payload:
            current_payload["status"] = frozen_payload["status"]
        current_hash = canonical_hash(current_payload)
        chain_hash = ledger.read_hash(biz_type, biz_id)
        if getattr(ledger, "requires_remote_hash", True):
            chain_ok = chain_hash == evidence.data_hash
        else:
            chain_ok = True
        consistent = (
            current_hash
            == canonical_hash(frozen_payload)
            == evidence.data_hash
            and chain_ok
        )
        photos_consistent = True
        current_photo_hash = None
        if biz_type == "WORK_ORDER":
            photos_consistent, current_photo_hash = photo_integrity(
                db, biz_id, app.state.upload_dir, evidence.photo_hash
            )
            if evidence.photo_hash is not None and not photos_consistent:
                consistent = False
        return VerifyResponse(
            consistent=consistent,
            expected_hash=evidence.data_hash,
            actual_hash=current_hash,
            photo_hash=current_photo_hash,
            photos_consistent=photos_consistent,
            evidence_status=evidence.status,
            simulated=evidence.simulated,
        )

    if enable_test_routes:
        @app.put(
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

    return app


if __name__ == "__main__":
    import uvicorn

    uvicorn.run("app.main:create_app", factory=True, reload=True)

