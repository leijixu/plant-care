from __future__ import annotations

import hashlib
import os
import uuid
from dataclasses import dataclass
from pathlib import Path

from fastapi import HTTPException, UploadFile
from PIL import Image, UnidentifiedImageError


MAX_PHOTOS = 5
MAX_PHOTO_BYTES = 5 * 1024 * 1024
CHUNK_SIZE = 1024 * 1024
ALLOWED_FORMATS = {
    "JPEG": (".jpg", "image/jpeg"),
    "PNG": (".png", "image/png"),
}
Image.MAX_IMAGE_PIXELS = 40_000_000


@dataclass(frozen=True)
class SavedPhoto:
    relative_path: str
    original_name: str
    size: int
    mime_type: str
    sha256: str


def default_upload_dir() -> Path:
    return Path(os.environ.get("PLANT_CARE_UPLOAD_DIR", "uploads")).resolve()


def _safe_original_name(name: str | None, fallback: str) -> str:
    if not name:
        return fallback
    cleaned = Path(name).name.strip()
    return (cleaned or fallback)[:255]


async def save_photo(upload: UploadFile, order_id: int, root: Path) -> SavedPhoto:
    order_dir = root / str(order_id)
    order_dir.mkdir(parents=True, exist_ok=True)
    temp_path = order_dir / f".upload-{uuid.uuid4().hex}.tmp"
    digest = hashlib.sha256()
    size = 0

    try:
        with temp_path.open("wb") as handle:
            while True:
                chunk = await upload.read(CHUNK_SIZE)
                if not chunk:
                    break
                size += len(chunk)
                if size > MAX_PHOTO_BYTES:
                    raise HTTPException(413, "each photo must be 5MB or smaller")
                digest.update(chunk)
                handle.write(chunk)

        if size == 0:
            raise HTTPException(400, "photo is empty")

        try:
            with Image.open(temp_path) as image:
                image.verify()
            with Image.open(temp_path) as image:
                image_format = image.format
        except (
            UnidentifiedImageError,
            OSError,
            SyntaxError,
            ValueError,
            Image.DecompressionBombError,
        ):
            raise HTTPException(400, "photo is not a valid image") from None

        if image_format not in ALLOWED_FORMATS:
            raise HTTPException(400, "only JPG and PNG photos are supported")

        extension, mime_type = ALLOWED_FORMATS[image_format]
        final_name = f"{uuid.uuid4().hex}{extension}"
        final_path = order_dir / final_name
        temp_path.replace(final_path)
        return SavedPhoto(
            relative_path=final_path.relative_to(root).as_posix(),
            original_name=_safe_original_name(upload.filename, final_name),
            size=size,
            mime_type=mime_type,
            sha256=digest.hexdigest(),
        )
    except Exception:
        temp_path.unlink(missing_ok=True)
        raise


def resolve_photo(root: Path, relative_path: str) -> Path:
    path = (root / relative_path).resolve()
    if root not in path.parents:
        raise HTTPException(400, "invalid photo path")
    return path


def file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        while chunk := handle.read(CHUNK_SIZE):
            digest.update(chunk)
    return digest.hexdigest()


def combine_photo_hashes(hashes: list[str]) -> str:
    payload = "\n".join(sorted(hashes)).encode("ascii")
    return hashlib.sha256(payload).hexdigest()


def remove_photo(root: Path, relative_path: str) -> None:
    try:
        resolve_photo(root, relative_path).unlink(missing_ok=True)
    except HTTPException:
        return
