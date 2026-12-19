from __future__ import annotations

from pathlib import Path

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile, status
from fastapi.responses import FileResponse
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ...auth import Identity, current_identity, require_roles
from ...evidence import EvidenceBackend, create_evidence, order_payload
from ...models import Evidence, WorkPhoto
from ...photos import (
    MAX_PHOTOS,
    SavedPhoto,
    combine_photo_hashes,
    remove_photo,
    resolve_photo,
    save_photo,
)
from ...schemas import PhotoVerifyResponse
from ...services.access import order_for_identity
from ...services.integrity import photo_integrity
from ...services.serializers import photo_json
from ..deps import get_ledger, get_session, get_upload_dir


router = APIRouter()


@router.post(
    "/api/work-orders/{order_id}/photos",
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_roles("worker"))],
)
async def upload_work_photos(
    order_id: int,
    photos: list[UploadFile] = File(...),
    identity: Identity = Depends(current_identity),
    db: Session = Depends(get_session),
    ledger: EvidenceBackend = Depends(get_ledger),
    upload_dir: Path = Depends(get_upload_dir),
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
            remove_photo(upload_dir, item.relative_path)

    try:
        for upload in photos:
            saved.append(
                await save_photo(upload, order.id, upload_dir)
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


@router.get(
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


# 必须在 /{photo_id} 之前注册，否则 "verify" 会被当作 photo_id 匹配。
@router.get(
    "/api/work-orders/{order_id}/photos/verify",
    dependencies=[
        Depends(require_roles("admin", "dispatcher", "worker", "customer"))
    ],
)
def verify_work_photos(
    order_id: int,
    identity: Identity = Depends(current_identity),
    db: Session = Depends(get_session),
    upload_dir: Path = Depends(get_upload_dir),
) -> PhotoVerifyResponse:
    order = order_for_identity(db, identity, order_id)
    evidence = db.scalar(
        select(Evidence).where(
            Evidence.biz_type == "WORK_ORDER",
            Evidence.biz_id == order.id,
        )
    )
    expected = evidence.photo_hash if evidence else None
    consistent, actual = photo_integrity(db, order.id, upload_dir, expected)
    return PhotoVerifyResponse(
        consistent=consistent,
        expected_photo_hash=expected,
        actual_photo_hash=actual,
    )


@router.get(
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
    upload_dir: Path = Depends(get_upload_dir),
):
    order = order_for_identity(db, identity, order_id)
    photo = db.get(WorkPhoto, photo_id)
    if photo is None or photo.order_id != order.id:
        raise HTTPException(404, "photo not found")
    path = resolve_photo(upload_dir, photo.path)
    if not path.is_file():
        raise HTTPException(404, "photo file not found")
    return FileResponse(
        path,
        media_type=photo.mime_type,
        filename=photo.original_name,
    )
