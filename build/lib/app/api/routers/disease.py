from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from ...auth import Identity, current_identity, require_roles
from ...models import DiseaseKb
from ...rag import RagEngine
from ...schemas import DiseaseKbCreate, DiseaseKbUpdate, DiseaseQuery
from ...services.serializers import disease_json
from ..deps import get_rag_engine, get_session


router = APIRouter()


@router.post(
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


@router.put(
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


@router.get(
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


@router.post(
    "/api/disease-kb/rebuild",
    dependencies=[Depends(require_roles("admin", "dispatcher"))],
)
def rebuild_disease_index(
    db: Session = Depends(get_session),
    rag: RagEngine = Depends(get_rag_engine),
):
    return rag.rebuild(db)


@router.post(
    "/api/disease/answer",
    dependencies=[
        Depends(require_roles("admin", "dispatcher", "worker", "customer"))
    ],
)
def disease_answer(
    body: DiseaseQuery,
    identity: Identity = Depends(current_identity),
    db: Session = Depends(get_session),
    rag: RagEngine = Depends(get_rag_engine),
):
    return rag.query(
        db,
        identity.id,
        body.query,
        body.species,
        body.top_k,
        body.candidate_k,
    )
