"""Yapı ve hasar fotoğrafları.

Dosyalar `SMARTHERITAGE_PHOTOS` klasörüne (varsayılan data/uploads) benzersiz adla
kaydedilir; veritabanında yalnızca kaydı tutulur. Kabul edilen biçimler: JPEG, PNG, WebP.
"""
from __future__ import annotations

import os
import uuid
from datetime import datetime
from pathlib import Path
from typing import Optional

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse
from sqlalchemy import event
from sqlalchemy.orm import Session

from app import models, schemas
from app.database import get_db
from app.routers.structures import get_or_404, get_structure

router = APIRouter(tags=["Fotoğraflar"])

MAX_BYTES = 10 * 1024 * 1024
FORMATS = {  # içerik türü -> (uzantı, dosyanın başındaki imza)
    "image/jpeg": (".jpg", (b"\xff\xd8\xff",)),
    "image/png": (".png", (b"\x89PNG\r\n\x1a\n",)),
    "image/webp": (".webp", (b"RIFF",)),
}


def photo_dir() -> Path:
    folder = Path(os.environ.get("SMARTHERITAGE_PHOTOS", "data/uploads"))
    folder.mkdir(parents=True, exist_ok=True)
    return folder


@event.listens_for(models.Photo, "after_delete")
def _remove_file(_mapper, _connection, photo: models.Photo) -> None:
    """Kayıt silinince (yapı ya da hasarla birlikte silinse de) dosyayı da siler."""
    try:
        (photo_dir() / photo.file_name).unlink(missing_ok=True)
    except OSError:
        pass


PHOTO_FIELDS = ("id", "structure_id", "damage_id", "original_name", "content_type", "size_bytes",
                "caption", "taken_at", "uploaded_at", "data_source")


def _out(photo: models.Photo) -> dict:
    return {**{f: getattr(photo, f) for f in PHOTO_FIELDS}, "url": f"/api/photos/{photo.id}/file"}


async def _save(upload: UploadFile) -> tuple[str, str, int]:
    content_type = (upload.content_type or "").lower()
    if content_type not in FORMATS:
        raise HTTPException(status_code=415, detail="Yalnızca JPEG, PNG ya da WebP fotoğraf yüklenebilir.")
    data = await upload.read(MAX_BYTES + 1)
    if not data:
        raise HTTPException(status_code=422, detail="Dosya boş.")
    if len(data) > MAX_BYTES:
        raise HTTPException(status_code=413, detail="Fotoğraf en fazla 10 MB olabilir.")
    extension, signatures = FORMATS[content_type]
    if not any(data.startswith(sig) for sig in signatures) or (
        content_type == "image/webp" and data[8:12] != b"WEBP"
    ):
        raise HTTPException(status_code=415, detail="Dosyanın içeriği belirtilen fotoğraf biçimiyle uyuşmuyor.")
    name = f"{uuid.uuid4().hex}{extension}"
    (photo_dir() / name).write_bytes(data)
    return name, content_type, len(data)


def _taken_at(value: Optional[str]) -> Optional[datetime]:
    if not value:
        return None
    try:
        moment = datetime.fromisoformat(value)
    except ValueError:
        raise HTTPException(status_code=422, detail="Çekim tarihi geçerli bir tarih değil.") from None
    if moment.tzinfo is not None:
        moment = moment.astimezone().replace(tzinfo=None)
    if moment > datetime.now():
        raise HTTPException(status_code=422, detail="Çekim tarihi gelecekte olamaz.")
    return moment


async def _create(db: Session, upload: UploadFile, caption, taken_at, data_source, **owner) -> dict:
    if data_source not in ("sentetik", "gercek"):
        raise HTTPException(status_code=422, detail="Veri kaynağı 'sentetik' ya da 'gercek' olmalıdır.")
    moment = _taken_at(taken_at)
    name, content_type, size = await _save(upload)
    photo = models.Photo(
        file_name=name,
        original_name=(upload.filename or name)[:255],
        content_type=content_type,
        size_bytes=size,
        caption=caption or None,
        taken_at=moment,
        data_source=data_source,
        **owner,
    )
    db.add(photo)
    db.commit()
    return _out(photo)


@router.get("/structures/{structure_id}/photos", response_model=list[schemas.PhotoOut])
def list_structure_photos(structure: models.Structure = Depends(get_structure)):
    return [_out(p) for p in sorted(structure.photos, key=lambda p: p.uploaded_at, reverse=True)]


@router.post("/structures/{structure_id}/photos", response_model=schemas.PhotoOut, status_code=201)
async def upload_structure_photo(
    structure: models.Structure = Depends(get_structure),
    file: UploadFile = File(...),
    caption: Optional[str] = Form(None),
    taken_at: Optional[str] = Form(None),
    data_source: str = Form("gercek"),
    db: Session = Depends(get_db),
):
    return await _create(db, file, caption, taken_at, data_source, structure_id=structure.id)


@router.get("/damages/{damage_id}/photos", response_model=list[schemas.PhotoOut])
def list_damage_photos(damage_id: int, db: Session = Depends(get_db)):
    damage = get_or_404(db, models.Damage, damage_id, "Hasar")
    return [_out(p) for p in sorted(damage.photos, key=lambda p: p.uploaded_at, reverse=True)]


@router.post("/damages/{damage_id}/photos", response_model=schemas.PhotoOut, status_code=201)
async def upload_damage_photo(
    damage_id: int,
    file: UploadFile = File(...),
    caption: Optional[str] = Form(None),
    taken_at: Optional[str] = Form(None),
    data_source: str = Form("gercek"),
    db: Session = Depends(get_db),
):
    get_or_404(db, models.Damage, damage_id, "Hasar")
    return await _create(db, file, caption, taken_at, data_source, damage_id=damage_id)


@router.get("/photos/{photo_id}/file", include_in_schema=False)
def photo_file(photo_id: int, db: Session = Depends(get_db)):
    photo = get_or_404(db, models.Photo, photo_id, "Fotoğraf")
    path = photo_dir() / photo.file_name
    if not path.is_file():
        raise HTTPException(status_code=404, detail="Fotoğraf dosyası diskte bulunamadı.")
    return FileResponse(path, media_type=photo.content_type)


@router.put("/photos/{photo_id}", response_model=schemas.PhotoOut)
def update_photo(photo_id: int, body: schemas.PhotoUpdate, db: Session = Depends(get_db)):
    photo = get_or_404(db, models.Photo, photo_id, "Fotoğraf")
    photo.caption = body.caption
    db.commit()
    return _out(photo)


@router.delete("/photos/{photo_id}", status_code=204)
def delete_photo(photo_id: int, db: Session = Depends(get_db)):
    db.delete(get_or_404(db, models.Photo, photo_id, "Fotoğraf"))
    db.commit()
