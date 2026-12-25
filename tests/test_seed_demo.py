"""Örnek veri betiği: beş yapı, temsilî görseller ve sentetik işaretleri."""
from datetime import datetime

import pytest
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app import models
from app.database import Base, get_db, make_engine
from app.main import app
from scripts import seed_demo

NOW = datetime(2026, 12, 1, 12)


@pytest.fixture
def session(tmp_path, monkeypatch):
    monkeypatch.setenv("SMARTHERITAGE_PHOTOS", str(tmp_path / "uploads"))
    engine = make_engine("sqlite://", poolclass=StaticPool)
    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    with Session() as db:
        seed_demo.seed(db, NOW)
        db.commit()
    yield Session
    engine.dispose()


def test_five_structures_with_components(session):
    with session() as db:
        structures = db.query(models.Structure).order_by(models.Structure.id).all()
        assert [s.name for s in structures] == [spec["fields"]["name"] for spec in seed_demo.STRUCTURES]
        assert len(structures) == 5
        assert structures[0].name == "Diyarbakır Surları"  # deneyler ilk yapıyı kullanır
        for structure in structures:
            assert len(structure.components) >= 5
            assert len(structure.seismic_events) == 1
            assert all(c.risk_assessments for c in structure.components)


def test_every_record_is_marked_synthetic(session):
    with session() as db:
        for model in (models.Damage, models.Measurement, models.MaintenanceRecord, models.Photo):
            sources = {row.data_source for row in db.query(model)}
            assert sources == {"sentetik"}, model.__name__


def test_representative_images_are_attached_and_copied(session, tmp_path):
    with session() as db:
        for structure in db.query(models.Structure):
            assert len(structure.photos) == 1
            assert "temsilî" in structure.photos[0].caption
        damage_photos = db.query(models.Photo).filter(models.Photo.damage_id.isnot(None)).all()
        assert damage_photos
        for photo in damage_photos:
            worst = max(o.severity for o in photo.damage.observations)
            assert worst >= seed_demo.PHOTO_MIN_SEVERITY
        files = {p.file_name for p in db.query(models.Photo)}
    on_disk = {p.name for p in (tmp_path / "uploads").iterdir()}
    assert files == on_disk


def test_images_are_served_by_api(session):
    def override():
        db = session()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override
    try:
        from fastapi.testclient import TestClient

        client = TestClient(app)
        structures = client.get("/api/structures").json()
        assert len(structures) == 5
        photos = client.get(f"/api/structures/{structures[2]['id']}/photos").json()
        assert len(photos) == 1
        response = client.get(f"/api/photos/{photos[0]['id']}/file")
        assert response.status_code == 200
        assert response.content.startswith(b"\x89PNG")
    finally:
        app.dependency_overrides.clear()


def test_seed_without_photos(tmp_path, monkeypatch):
    monkeypatch.setenv("SMARTHERITAGE_PHOTOS", str(tmp_path / "uploads"))
    engine = make_engine("sqlite://", poolclass=StaticPool)
    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    with Session() as db:
        seed_demo.seed(db, NOW, with_photos=False)
        assert db.query(models.Photo).count() == 0
    engine.dispose()
