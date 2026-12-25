"""Deney 4 ve 5: API yanıt süreleri, hata oranı ve hatalı girdilerin reddedilmesi.

Ölçümler FastAPI test istemcisiyle, ağ gecikmesi olmadan, dosya tabanlı geçici bir
SQLite veritabanı üzerinde yapılır. Süreler çalıştırılan bilgisayara bağlıdır.
"""
from __future__ import annotations

import os
import platform
import statistics
import tempfile
import time
from datetime import datetime, timedelta
from pathlib import Path

import pandas as pd
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import sessionmaker

from app import models
from app.database import Base, get_db, make_engine
from app.main import app
from experiments import common
from scripts.seed_demo import seed

PHOTO = b"\xff\xd8\xff\xe0" + bytes(range(256)) * 800  # yaklaşık 200 KB, JPEG imzalı
REPEAT = 100
REPEAT_HEAVY = 30
BULK_SIZE = 1000


def make_client(folder: str):
    os.environ["SMARTHERITAGE_PHOTOS"] = str(Path(folder) / "uploads")
    engine = make_engine(f"sqlite:///{Path(folder) / 'deney.db'}")
    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    with Session() as db:
        seed(db, datetime.now(), with_photos=False)
        db.commit()

    def override():
        db = Session()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override
    return TestClient(app), Session, engine


def ago(**kw) -> str:
    return (datetime.now() - timedelta(**kw)).isoformat()


def measure(label: str, call, repeat: int) -> dict:
    durations, errors = [], 0
    for index in range(repeat):
        started = time.perf_counter()
        response = call(index)
        durations.append((time.perf_counter() - started) * 1000)
        errors += response.status_code >= 400
    ordered = sorted(durations)
    return {"İşlem": label, "Tekrar": repeat, "Ortalama (ms)": statistics.mean(durations),
            "Ortanca (ms)": statistics.median(durations), "%95 (ms)": ordered[int(0.95 * (repeat - 1))],
            "En uzun (ms)": ordered[-1], "Hata": errors}


def performance(client) -> pd.DataFrame:
    bulk = [{"measured_at": ago(days=1, seconds=i), "temperature_c": 10.0, "humidity_pct": 50.0} for i in range(BULK_SIZE)]
    rows = [
        measure("Yapı listesi (GET)", lambda i: client.get("/api/structures"), REPEAT),
        measure("Bileşen riski (GET)", lambda i: client.get(f"/api/components/{i % 10 + 1}/risk"), REPEAT),
        measure("Risk geçmişi, 13 nokta (GET)", lambda i: client.get(f"/api/components/{i % 10 + 1}/risk/history"), REPEAT_HEAVY),
        measure("Öncelik sıralaması, 10 bileşen (GET)", lambda i: client.get("/api/structures/1/priorities"), REPEAT_HEAVY),
        measure("Yapı paneli (GET)", lambda i: client.get("/api/structures/1/dashboard"), REPEAT_HEAVY),
        measure("Ölçüm kaydı (POST)", lambda i: client.post(f"/api/components/{i % 10 + 1}/measurements",
                json={"temperature_c": 12.5, "humidity_pct": 55.0, "measured_at": ago(minutes=i + 1)}), REPEAT),
        measure("Hasar kaydı (POST)", lambda i: client.post(f"/api/components/{i % 10 + 1}/damages",
                json={"type_code": "renk_degisimi", "severity": 1, "observed_at": ago(minutes=i + 1)}), REPEAT),
        measure(f"Toplu ölçüm, {BULK_SIZE} satır (POST)", lambda i: client.post("/api/components/1/measurements/bulk", json=bulk), 5),
        measure("Ne olur? deprem senaryosu, şiddet IX (GET)",
                lambda i: client.get("/api/structures/1/priorities", params={"scenario_intensity": 9}), REPEAT_HEAVY),
        measure("Yapı karşılaştırma, tüm yapılar (GET)", lambda i: client.get("/api/comparison"), REPEAT_HEAVY),
        measure("Fotoğraf yükleme, 200 KB (POST)", lambda i: client.post(
            "/api/damages/1/photos", files={"file": ("foto.jpg", PHOTO, "image/jpeg")}), REPEAT_HEAVY),
    ]
    return pd.DataFrame(rows)


INVALID_CASES = [
    ("Boş yapı adı", "POST", "/api/structures", {"name": ""}, 422),
    ("Zorunlu alan eksik (yapı adı)", "POST", "/api/structures", {}, 422),
    ("Deprem şiddeti aralık dışı (13)", "POST", "/api/structures", {"name": "X", "scenario_intensity": 13}, 422),
    ("Enlem aralık dışı", "POST", "/api/structures", {"name": "X", "latitude": 120}, 422),
    ("Bilinmeyen yığma tipi", "POST", "/api/structures/1/components", {"name": "B", "masonry_typology": "beton"}, 422),
    ("Hasar şiddeti 0", "POST", "/api/components/1/damages", {"type_code": "yapisal_catlak", "severity": 0}, 422),
    ("Hasar şiddeti 6", "POST", "/api/components/1/damages", {"type_code": "yapisal_catlak", "severity": 6}, 422),
    ("Hasar şiddeti metin", "POST", "/api/components/1/damages", {"type_code": "yapisal_catlak", "severity": "ağır"}, 422),
    ("Hasar şiddeti eksik", "POST", "/api/components/1/damages", {"type_code": "yapisal_catlak"}, 422),
    ("Bilinmeyen hasar türü", "POST", "/api/components/1/damages", {"type_code": "bilinmeyen", "severity": 3}, 422),
    ("Gelecek tarihli hasar", "POST", "/api/components/1/damages",
     {"type_code": "yapisal_catlak", "severity": 3, "observed_at": "2999-01-01T00:00:00"}, 422),
    ("Geçersiz veri kaynağı", "POST", "/api/components/1/damages",
     {"type_code": "yapisal_catlak", "severity": 3, "data_source": "uydurma"}, 422),
    ("Geçersiz tarih biçimi", "POST", "/api/components/1/damages",
     {"type_code": "yapisal_catlak", "severity": 3, "observed_at": "dün"}, 422),
    ("Boş ölçüm", "POST", "/api/components/1/measurements", {}, 422),
    ("Nem %101", "POST", "/api/components/1/measurements", {"humidity_pct": 101}, 422),
    ("Nem negatif", "POST", "/api/components/1/measurements", {"humidity_pct": -5}, 422),
    ("Sıcaklık 75 °C", "POST", "/api/components/1/measurements", {"temperature_c": 75}, 422),
    ("Sıcaklık metin", "POST", "/api/components/1/measurements", {"temperature_c": "sıcak"}, 422),
    ("Gelecek tarihli ölçüm", "POST", "/api/components/1/measurements",
     {"temperature_c": 20, "measured_at": "2999-01-01T00:00:00"}, 422),
    ("Toplu ölçümde tek hatalı satır", "POST", "/api/components/1/measurements/bulk",
     [{"temperature_c": 10}, {"humidity_pct": 500}], 422),
    ("Boş toplu ölçüm", "POST", "/api/components/1/measurements/bulk", [], 422),
    ("Geçersiz bakım türü", "POST", "/api/components/1/maintenance", {"kind": "boyama"}, 422),
    ("Deprem şiddeti 0", "POST", "/api/structures/1/seismic-events", {"intensity": 0}, 422),
    ("Deprem şiddeti eksik", "POST", "/api/structures/1/seismic-events", {"magnitude": 7.7}, 422),
    ("Olmayan bileşene hasar", "POST", "/api/components/99999/damages", {"type_code": "yapisal_catlak", "severity": 3}, 404),
    ("Olmayan bileşene ölçüm", "POST", "/api/components/99999/measurements", {"temperature_c": 5}, 404),
    ("Olmayan yapıya bileşen", "POST", "/api/structures/99999/components", {"name": "B"}, 404),
    ("Olmayan depreme bağlı hasar", "POST", "/api/components/1/damages",
     {"type_code": "yapisal_catlak", "severity": 3, "seismic_event_id": 99999}, 404),
    ("Geçersiz JSON gövdesi", "RAW", "/api/components/1/measurements", "{bozuk", 422),
    ("Ne olur? şiddeti 13", "GET", "/api/structures/1/priorities?scenario_intensity=13", None, 422),
    ("Ölçüm düzeltmede nem %150", "PUT", "/api/measurements/1", {"humidity_pct": 150}, 422),
    ("Hasarın tek gözlemini silme", "DELETE", "/api/observations/LAST_SINGLE", None, 409),
    ("Fotoğraf yerine metin dosyası", "FILE", "/api/damages/1/photos", ("not.txt", b"merhaba", "text/plain"), 415),
    ("JPEG diye gönderilen sahte dosya", "FILE", "/api/damages/1/photos", ("foto.jpg", b"GIF89a....", "image/jpeg"), 415),
    ("Boş fotoğraf dosyası", "FILE", "/api/damages/1/photos", ("bos.jpg", b"", "image/jpeg"), 422),
    ("Ters tarih aralığı (risk geçmişi)", "GET", "/api/components/1/risk/history?start=2026-06-01T00:00:00&end=2026-01-01T00:00:00", None, 422),
]

COUNTED = [models.Structure, models.Component, models.Damage, models.DamageObservation, models.Measurement,
           models.MaintenanceRecord, models.SeismicEvent, models.Photo]


def row_counts(Session) -> dict:
    with Session() as db:
        return {m.__tablename__: db.scalar(select(func.count()).select_from(m)) for m in COUNTED}


def single_observation_id(Session) -> int:
    """Tek gözlemi olan bir hasarın gözlemi (silinememesi gerekir)."""
    with Session() as db:
        for damage in db.scalars(select(models.Damage)):
            if len(damage.observations) == 1:
                return damage.observations[0].id
    raise RuntimeError("Tek gözlemli hasar bulunamadı.")


def invalid_inputs(client, Session) -> tuple[pd.DataFrame, bool]:
    before = row_counts(Session)
    rows = []
    for label, method, path, body, expected in INVALID_CASES:
        if "LAST_SINGLE" in path:
            path = path.replace("LAST_SINGLE", str(single_observation_id(Session)))
        if method == "GET":
            response = client.get(path)
        elif method == "PUT":
            response = client.put(path, json=body)
        elif method == "DELETE":
            response = client.delete(path)
        elif method == "FILE":
            response = client.post(path, files={"file": body})
        elif method == "RAW":
            response = client.post(path, content=body, headers={"Content-Type": "application/json"})
        else:
            response = client.post(path, json=body)
        rows.append({"Hatalı girdi": label, "Beklenen": expected, "Alınan": response.status_code,
                     "Sonuç": "Reddedildi" if response.status_code == expected else "BAŞARISIZ"})
    return pd.DataFrame(rows), before == row_counts(Session)


def run() -> str:
    with tempfile.TemporaryDirectory() as folder:
        client, Session, engine = make_client(folder)
        try:
            with Session() as db:
                counts = (db.query(models.Structure).count(), db.query(models.Component).count(),
                          db.query(models.Measurement).count())
            invalid, unchanged = invalid_inputs(client, Session)
            timings = performance(client)
        finally:
            app.dependency_overrides.clear()
            engine.dispose()
    rejected = int((invalid["Sonuç"] == "Reddedildi").sum())
    requests = int(timings["Tekrar"].sum())
    errors = int(timings["Hata"].sum())
    return "\n\n".join(
        [
            "## Deney 4 – Sistem performansı",
            f"Ortam: Python {platform.python_version()}, {platform.system()} {platform.machine()}. Veritabanında {counts[0]} yapı, "
            f"{counts[1]} bileşen ve yaklaşık {f'{round(counts[2], -2):,.0f}'.replace(',', '.')} ölçüm vardır; risk hesabı her bileşen için son 365 günün ölçümlerini okur. Süreler ağ gecikmesi içermez ve bilgisayara göre değişir.",
            common.save_table(timings, "tablo_deney4_performans", digits=1),
            f"Toplam {requests} geçerli istekte hata sayısı: {errors}.",
            "## Deney 5 – Hatalı ve eksik verilerin kontrolü",
            common.save_table(invalid, "tablo_deney5_hatali_girdi"),
            f"{len(invalid)} hatalı girdinin {rejected} tanesi beklenen kodla reddedildi. "
            f"Denemelerden sonra veritabanındaki kayıt sayıları {'değişmedi' if unchanged else 'DEĞİŞTİ'}.",
        ]
    )


if __name__ == "__main__":
    print(run())
